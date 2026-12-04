#!/usr/bin/env python3
"""Generate Stock Ticker Trading Terminal SVG assets and README.md for GitHub Profile."""

from __future__ import annotations

import base64
import datetime as dt
import html
import json
import math
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"
SOCIAL_DIR = ASSETS_DIR / "social"
BADGES_DIR = ASSETS_DIR / "badges"
CONFIG_PATH = ROOT / "config.json"

THEME = {
    "bg": "#0D1117",
    "bg_deep": "#0B0F14",
    "card": "#111820",
    "card_inner": "#0D1117",
    "border": "#252D38",
    "grid": "#1B232E",
    "green": "#2ECC71",
    "red": "#FF5252",
    "blue": "#3182CE",
    "yellow": "#F1D75B",
    "purple": "#A371F7",
    "text": "#E6EDF3",
    "muted": "#8B949E",
    "dim": "#586069",
    "volume": "#384352",
}

LEVEL_COLORS = {
    0: "#161B22",
    1: "#0E4429",
    2: "#006D32",
    3: "#26A641",
    4: "#39D353",
}

LANG_COLORS = {
    "TypeScript": "#3182CE",
    "JavaScript": "#F1D75B",
    "Python": "#2ECC71",
    "Vue": "#41B883",
    "HTML": "#FF5252",
    "CSS": "#563D7C",
    "Go": "#00ADD8",
    "Rust": "#DEA584",
    "Java": "#B07219",
    "C#": "#178600",
    "C++": "#F34B7D",
    "Shell": "#89E051",
    "Markdown": "#6B8EBF",
}

FONT_SANS = "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
FONT_MONO = "'JetBrains Mono', 'Fira Code', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"


def esc(value: Any) -> str:
    """Escape text for safe XML/SVG interpolation."""
    return html.escape(str(value), quote=True)


def wrap_lines(text: str, max_chars: int, max_lines: int = 2) -> list[str]:
    """Word-wrap text cleanly without mid-word breaks."""
    words = text.strip().split()
    if not words:
        return []
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
            if len(lines) >= max_lines:
                break
    if current and len(lines) < max_lines:
        lines.append(current)
    if len(lines) == max_lines and len(" ".join(words)) > len(" ".join(lines)):
        if len(lines[-1]) > max_chars - 3:
            lines[-1] = lines[-1][: max_chars - 3].rstrip() + "..."
        elif not lines[-1].endswith("..."):
            lines[-1] = lines[-1] + "..."
    return lines


def load_config() -> dict[str, Any]:
    """Load user-customizable dashboard metadata from config.json."""
    with CONFIG_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def http_get_json(url: str, token: str | None = None) -> Any:
    """Fetch JSON via HTTP GET with optional Bearer token."""
    headers = {"User-Agent": "Razor404-Stock-Dashboard"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def http_post_graphql(query: str, variables: dict[str, Any], token: str) -> Any:
    """Execute a GitHub GraphQL query."""
    payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "User-Agent": "Razor404-Stock-Dashboard",
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_github_graphql(username: str, token: str) -> dict[str, Any] | None:
    """Fetch rich user profile, contributions, and repositories via GraphQL."""
    query = """
    query($login: String!) {
      user(login: $login) {
        login
        name
        bio
        location
        company
        websiteUrl
        avatarUrl
        url
        followers { totalCount }
        repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, orderBy: {field: STARGAZERS, direction: DESC}) {
          totalCount
          nodes {
            name
            description
            url
            stargazerCount
            forkCount
            pushedAt
            isArchived
            primaryLanguage { name color }
            languages(first: 8, orderBy: {field: SIZE, direction: DESC}) {
              edges {
                size
                node { name color }
              }
            }
          }
        }
        contributionsCollection {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                date
                contributionCount
                contributionLevel
              }
            }
          }
        }
      }
    }
    """
    try:
        res = http_post_graphql(query, {"login": username}, token)
        return res.get("data", {}).get("user")
    except Exception:
        return None


def parse_public_contributions_html(raw_html: str) -> tuple[int, list[dict[str, Any]]]:
    """Parse GitHub's public /users/<username>/contributions HTML fragment."""
    m_total = re.search(r"([\d,]+)\s+contributions?\s+in\s+the\s+last\s+year", raw_html)
    total = int(m_total.group(1).replace(",", "")) if m_total else 0

    day_matches = re.findall(
        r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*data-level="(\d)"', raw_html
    )
    tooltips = dict(
        re.findall(r'for="(contribution-day-component-[^"]+)"[^>]*>([^<]+)<', raw_html)
    )
    id_by_date = dict(
        re.findall(
            r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*id="(contribution-day-component-[^"]+)"',
            raw_html,
        )
    )

    days: list[dict[str, Any]] = []
    for date_str, lvl_str in sorted(set(day_matches), key=lambda item: item[0]):
        cid = id_by_date.get(date_str, "")
        tip = tooltips.get(cid, "")
        count_match = re.match(r"^(\d+)\s+contribution", tip.strip())
        if count_match:
            count = int(count_match.group(1))
        elif int(lvl_str) > 0:
            count = int(lvl_str)
        else:
            count = 0
        days.append({"date": date_str, "level": int(lvl_str), "count": count})
    return total, days


def compute_streaks(days: list[dict[str, Any]]) -> tuple[int, int]:
    """Return (current_streak, longest_streak) from ordered daily records."""
    if not days:
        return 0, 0
    longest = 0
    running = 0
    for day in days:
        if day["count"] > 0 or day["level"] > 0:
            running += 1
            longest = max(longest, running)
        else:
            running = 0

    # Current streak checks from the most recent day (allowing today to be 0 if yesterday was active)
    current = 0
    idx = len(days) - 1
    if idx >= 0 and days[idx]["count"] == 0 and days[idx]["level"] == 0:
        idx -= 1
    while idx >= 0 and (days[idx]["count"] > 0 or days[idx]["level"] > 0):
        current += 1
        idx -= 1
    return current, longest


def collect_github_data(username: str) -> dict[str, Any]:
    """Collect real GitHub profile, repo, language, and contribution metrics."""
    token = os.environ.get("GITHUB_TOKEN") or None
    gql_user = fetch_github_graphql(username, token) if token else None

    if gql_user:
        level_map = {
            "NONE": 0,
            "FIRST_QUARTILE": 1,
            "SECOND_QUARTILE": 2,
            "THIRD_QUARTILE": 3,
            "FOURTH_QUARTILE": 4,
        }
        cal = gql_user["contributionsCollection"]["contributionCalendar"]
        days = []
        for week in cal["weeks"]:
            for d in week["contributionDays"]:
                days.append(
                    {
                        "date": d["date"],
                        "count": int(d["contributionCount"]),
                        "level": level_map.get(d["contributionLevel"], 0),
                    }
                )
        days.sort(key=lambda x: x["date"])

        repos = []
        lang_bytes: dict[str, int] = {}
        total_stars = 0
        for node in gql_user["repositories"]["nodes"]:
            total_stars += int(node["stargazerCount"])
            primary_lang = (node.get("primaryLanguage") or {}).get("name") or "Other"
            repos.append(
                {
                    "name": node["name"],
                    "description": node["description"] or "No description provided.",
                    "url": node["url"],
                    "stars": int(node["stargazerCount"]),
                    "forks": int(node["forkCount"]),
                    "language": primary_lang,
                    "pushed_at": node["pushedAt"],
                    "archived": bool(node["isArchived"]),
                }
            )
            for edge in node["languages"]["edges"]:
                lname = edge["node"]["name"]
                lang_bytes[lname] = lang_bytes.get(lname, 0) + int(edge["size"])

        cur_streak, long_streak = compute_streaks(days)
        return {
            "username": gql_user["login"],
            "name": gql_user.get("name"),
            "bio": gql_user.get("bio"),
            "location": gql_user.get("location"),
            "blog": gql_user.get("websiteUrl"),
            "avatar_url": gql_user.get("avatarUrl"),
            "html_url": gql_user.get("url"),
            "followers": int(gql_user["followers"]["totalCount"]),
            "public_repos": int(gql_user["repositories"]["totalCount"]),
            "total_stars": total_stars,
            "repos": repos,
            "lang_bytes": lang_bytes,
            "total_contributions": int(cal["totalContributions"]),
            "days": days,
            "current_streak": cur_streak,
            "longest_streak": long_streak,
        }

    # Unauthenticated / offline fallback
    user_json: dict[str, Any] = {
        "login": username,
        "name": None,
        "bio": None,
        "location": None,
        "blog": None,
        "avatar_url": None,
        "html_url": f"https://github.com/{username}",
        "followers": 0,
        "public_repos": 0,
    }
    repos: list[dict[str, Any]] = []
    lang_bytes: dict[str, int] = {}

    try:
        user_json = http_get_json(f"https://api.github.com/users/{username}")
        raw_repos = http_get_json(
            f"https://api.github.com/users/{username}/repos?per_page=100&sort=updated"
        )
        for r in raw_repos:
            if r.get("fork"):
                continue
            repos.append(
                {
                    "name": r["name"],
                    "description": r.get("description") or "No description provided.",
                    "url": r["html_url"],
                    "stars": int(r.get("stargazers_count", 0)),
                    "forks": int(r.get("forks_count", 0)),
                    "language": r.get("language") or "Other",
                    "pushed_at": r.get("pushed_at"),
                    "archived": bool(r.get("archived", False)),
                }
            )
            if r.get("languages_url"):
                try:
                    langs = http_get_json(r["languages_url"])
                    for k, v in langs.items():
                        lang_bytes[k] = lang_bytes.get(k, 0) + int(v)
                except Exception:
                    pass
    except Exception:
        pass

    days: list[dict[str, Any]] = []
    total_contributions = 0
    local_contrib = ROOT / "contrib_raw.html"
    try:
        req = urllib.request.Request(
            f"https://github.com/users/{username}/contributions",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        raw_html = urllib.request.urlopen(req, timeout=15).read().decode("utf-8")
        total_contributions, days = parse_public_contributions_html(raw_html)
    except Exception:
        if local_contrib.exists():
            total_contributions, days = parse_public_contributions_html(
                local_contrib.read_text(encoding="utf-8")
            )

    if not days:
        today = dt.date.today()
        days = [
            {"date": (today - dt.timedelta(days=i)).isoformat(), "level": 0, "count": 0}
            for i in range(369, -1, -1)
        ]

    cur_streak, long_streak = compute_streaks(days)
    total_stars = sum(r["stars"] for r in repos)

    return {
        "username": user_json.get("login") or username,
        "name": user_json.get("name"),
        "bio": user_json.get("bio"),
        "location": user_json.get("location"),
        "blog": user_json.get("blog"),
        "avatar_url": user_json.get("avatar_url"),
        "html_url": user_json.get("html_url") or f"https://github.com/{username}",
        "followers": int(user_json.get("followers", 0)),
        "public_repos": int(user_json.get("public_repos", 0)),
        "total_stars": total_stars,
        "repos": sorted(repos, key=lambda r: (r["stars"], r["pushed_at"] or ""), reverse=True),
        "lang_bytes": lang_bytes,
        "total_contributions": total_contributions,
        "days": days,
        "current_streak": cur_streak,
        "longest_streak": long_streak,
    }


def get_avatar_data_uri(avatar_url: str | None) -> str:
    """Return a base64 data URI for the avatar so GitHub SVG camo renders it reliably."""
    avatar_path = ASSETS_DIR / "avatar.png"
    if avatar_url:
        try:
            req = urllib.request.Request(avatar_url, headers={"User-Agent": "Mozilla/5.0"})
            data = urllib.request.urlopen(req, timeout=15).read()
            avatar_path.write_bytes(data)
        except Exception:
            pass

    if avatar_path.exists():
        raw = avatar_path.read_bytes()
        mime = "image/jpeg" if raw[:3] == b"\xff\xd8\xff" else "image/png"
        b64 = base64.b64encode(raw).decode("ascii")
        return f"data:{mime};base64,{b64}"
    return ""


def build_weekly_candles(days: list[dict[str, Any]]) -> dict[str, Any]:
    """Build 26 weeks of OHLC + volume data from daily GitHub contributions."""
    padded = list(days)
    if len(padded) < 210:
        today = dt.date.today()
        missing = 210 - len(padded)
        prefix = [
            {"date": (today - dt.timedelta(days=len(padded) + i)).isoformat(), "count": 0, "level": 0}
            for i in range(missing, 0, -1)
        ]
        padded = prefix + padded

    # Group into 7-day weeks ending at the most recent day
    tail = padded[-30 * 7 :]
    weekly_totals: list[int] = []
    weekly_peaks: list[int] = []
    for i in range(0, len(tail), 7):
        chunk = tail[i : i + 7]
        if len(chunk) == 7:
            weekly_totals.append(sum(d["count"] for d in chunk))
            weekly_peaks.append(max(d["count"] for d in chunk))

    # Keep 30 weeks so we can compute a 4-week rolling index for the last 26 weeks
    while len(weekly_totals) < 30:
        weekly_totals.insert(0, 0)
        weekly_peaks.insert(0, 0)

    rolling_4w = [sum(weekly_totals[i - 3 : i + 1]) for i in range(3, len(weekly_totals))]
    candles = []
    for idx in range(1, len(rolling_4w)):
        open_val = float(rolling_4w[idx - 1])
        close_val = float(rolling_4w[idx])
        vol = weekly_totals[idx + 3]
        peak = weekly_peaks[idx + 3]
        high_val = max(open_val, close_val) + max(0.0, peak * 0.45)
        low_val = max(0.0, min(open_val, close_val) - max(0.0, (open_val - close_val) * 0.2))
        candles.append(
            {
                "open": open_val,
                "close": close_val,
                "high": high_val,
                "low": low_val,
                "volume": vol,
                "bullish": close_val >= open_val,
            }
        )

    candles = candles[-26:]
    last_30_days = sum(d["count"] for d in padded[-30:])
    prev_30_days = sum(d["count"] for d in padded[-60:-30]) if len(padded) >= 60 else 0
    if prev_30_days > 0:
        pct_change = ((last_30_days - prev_30_days) / prev_30_days) * 100.0
    elif last_30_days > 0:
        pct_change = 100.0
    else:
        pct_change = 0.0

    return {
        "candles": candles,
        "last_30_days": last_30_days,
        "pct_change": pct_change,
    }


def build_profile_banner_svg(
    cfg: dict[str, Any], gh: dict[str, Any], market: dict[str, Any], avatar_uri: str
) -> str:
    """Render Section A: Stock Profile / Terminal Header SVG (900x208)."""
    ticker = cfg.get("ticker_symbol") or f"${gh['username'].upper()}"
    display_name = gh.get("name") or cfg.get("display_name") or gh["username"]
    role = cfg.get("role") or "[Your Developer Role]"
    location = gh.get("location") or cfg.get("location") or "[Your City, Country]"
    status = (cfg.get("status") or "BUILDING").upper()
    sector = (cfg.get("sector_badge") or "SOFTWARE ENGINEERING").upper()
    headline = cfg.get("headline") or gh.get("bio") or "Building reliable software and developer tools."

    price_val = f"{market['last_30_days']:,.2f}"
    pct = market["pct_change"]
    if pct > 0:
        delta_text = f"▲ +{pct:.1f}% · 4 weeks"
        delta_color = THEME["green"]
    elif pct < 0:
        delta_text = f"▼ {pct:.1f}% · 4 weeks"
        delta_color = THEME["red"]
    else:
        delta_text = "— 0.0% · 4 weeks"
        delta_color = THEME["muted"]

    specs = ["TypeScript", "Python", "Node.js", "REST APIs", "Git"]
    if gh["lang_bytes"]:
        top_langs = sorted(gh["lang_bytes"].items(), key=lambda x: x[1], reverse=True)[:5]
        specs = [lang for lang, _ in top_langs]

    spec_pills = []
    sx = 126
    for spec in specs:
        pw = max(62, len(spec) * 7 + 20)
        if sx + pw > 690:
            break
        spec_pills.append(
            f'<rect x="{sx}" y="158" width="{pw}" height="22" rx="6" fill="#151D28" stroke="#252D38" stroke-width="1"/>'
            f'<text x="{sx + pw / 2:.1f}" y="173" text-anchor="middle" fill="{THEME["muted"]}" font-family="{FONT_MONO}" font-size="10.5">{esc(spec)}</text>'
        )
        sx += pw + 8

    avatar_markup = (
        f'<image href="{avatar_uri}" x="28" y="60" width="78" height="78" clip-path="url(#avatarClip)" preserveAspectRatio="xMidYMid slice"/>'
        if avatar_uri
        else f'<rect x="28" y="60" width="78" height="78" rx="39" fill="#162233"/>'
             f'<text x="67" y="106" text-anchor="middle" fill="{THEME["text"]}" font-family="{FONT_MONO}" font-size="22" font-weight="700">{esc(gh["username"][:2].upper())}</text>'
    )

    sector_w = max(140, len(sector) * 6.5 + 56)
    sector_x = 126 + len(ticker) * 15 + 16
    status_x = sector_x + sector_w + 10
    status_w = max(92, len(status) * 7 + 34)

    subtitle_line = wrap_lines(f"{display_name}  ·  {role}  ·  {location}", max_chars=58, max_lines=1)[0]
    headline_line = wrap_lines(headline, max_chars=56, max_lines=1)[0]

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 208" width="100%" role="img" aria-label="{esc(ticker)} Stock Profile Header">
  <defs>
    <clipPath id="avatarClip">
      <circle cx="67" cy="99" r="39"/>
    </clipPath>
    <filter id="greenGlow" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="2.5" result="blur"/>
      <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    <style>
      @keyframes pulseDot {{
        0%, 100% {{ opacity: 1; }}
        50% {{ opacity: 0.35; }}
      }}
      @keyframes blinkCursor {{
        0%, 49% {{ opacity: 1; }}
        50%, 100% {{ opacity: 0; }}
      }}
      .pulse {{ animation: pulseDot 2.2s ease-in-out infinite; }}
      .cursor {{ animation: blinkCursor 1.1s steps(1, end) infinite; }}
    </style>
  </defs>

  <rect x="1" y="1" width="898" height="206" rx="14" fill="{THEME["bg"]}" stroke="{THEME["border"]}" stroke-width="1.2"/>
  <path d="M1 15 A14 14 0 0 1 15 1 H885 A14 14 0 0 1 899 15 V36 H1 Z" fill="{THEME["card"]}"/>
  <line x1="1" y1="36" x2="899" y2="36" stroke="{THEME["border"]}" stroke-width="1"/>

  <circle cx="22" cy="18.5" r="5" fill="#FF5F56"/>
  <circle cx="40" cy="18.5" r="5" fill="#FFBD2E"/>
  <circle cx="58" cy="18.5" r="5" fill="#27C93F"/>
  <text x="450" y="22" text-anchor="middle" fill="{THEME["muted"]}" font-family="{FONT_MONO}" font-size="11" letter-spacing="1">GITHUB TRADING TERMINAL  ·  @{esc(gh["username"].upper())}  ·  PROFILE OVERVIEW</text>
  <circle cx="826" cy="18.5" r="4" fill="{THEME["green"]}" filter="url(#greenGlow)" class="pulse"/>
  <text x="838" y="22" fill="{THEME["green"]}" font-family="{FONT_MONO}" font-size="10.5" font-weight="700">ONLINE</text>

  {avatar_markup}
  <circle cx="67" cy="99" r="39" fill="none" stroke="{THEME["green"]}" stroke-width="2.2"/>
  <circle cx="96" cy="128" r="6" fill="{THEME["bg"]}"/>
  <circle cx="96" cy="128" r="4" fill="{THEME["green"]}" filter="url(#greenGlow)" class="pulse"/>

  <text x="126" y="83" fill="{THEME["text"]}" font-family="{FONT_SANS}" font-size="25" font-weight="800" letter-spacing="-0.4">{esc(ticker)}</text>

  <rect x="{sector_x}" y="62" width="{sector_w:.0f}" height="24" rx="12" fill="#132238" stroke="#26456E" stroke-width="1"/>
  <text x="{sector_x + sector_w / 2:.1f}" y="78" text-anchor="middle" fill="#63B3ED" font-family="{FONT_MONO}" font-size="10" font-weight="700" letter-spacing="0.6">SECTOR · {esc(sector)}</text>

  <rect x="{status_x:.0f}" y="62" width="{status_w:.0f}" height="24" rx="12" fill="#0F291E" stroke="#1E5C3E" stroke-width="1"/>
  <circle cx="{status_x + 14:.0f}" cy="74" r="3.5" fill="{THEME["green"]}" class="pulse"/>
  <text x="{status_x + 24:.0f}" y="78" fill="{THEME["green"]}" font-family="{FONT_MONO}" font-size="10" font-weight="700" letter-spacing="0.6">{esc(status)}</text>

  <text x="126" y="109" fill="{THEME["text"]}" font-family="{FONT_SANS}" font-size="13.5" font-weight="600">{esc(subtitle_line)}</text>

  <text x="126" y="138" fill="{THEME["green"]}" font-family="{FONT_MONO}" font-size="12.5" font-weight="700">&gt;_ <tspan fill="#C9D1D9" font-weight="400">{esc(headline_line)}</tspan><tspan fill="{THEME["green"]}" class="cursor">_</tspan></text>

  {"".join(spec_pills)}

  <line x1="704" y1="56" x2="704" y2="184" stroke="{THEME["border"]}" stroke-width="1"/>
  <text x="872" y="72" text-anchor="end" fill="{THEME["muted"]}" font-family="{FONT_MONO}" font-size="10" letter-spacing="0.8">30D ACTIVITY INDEX</text>
  <text x="872" y="108" text-anchor="end" fill="{THEME["text"]}" font-family="{FONT_MONO}" font-size="30" font-weight="800">{esc(price_val)}</text>
  <text x="872" y="131" text-anchor="end" fill="{delta_color}" font-family="{FONT_MONO}" font-size="12" font-weight="600">{esc(delta_text)}</text>
  <text x="872" y="173" text-anchor="end" fill="{THEME["dim"]}" font-family="{FONT_MONO}" font-size="10">REPOS: {gh["public_repos"]}  ·  FOLLOWERS: {gh["followers"]}</text>
</svg>
'''


def build_stock_chart_svg(gh: dict[str, Any], market: dict[str, Any]) -> str:
    """Render Section B: 26-Week Candlestick + Volume Chart SVG (900x368)."""
    candles = market["candles"]
    max_price = max((c["high"] for c in candles), default=0.0)
    max_vol = max((c["volume"] for c in candles), default=0)
    has_activity = max_price > 0 or max_vol > 0

    chart_x0, chart_x1 = 30, 824
    chart_y0, chart_y1 = 68, 240
    vol_y0, vol_y1 = 256, 314

    y_scale_max = max(20.0, math.ceil(max_price / 5.0) * 5.0) if has_activity else 20.0
    vol_scale_max = max(10, max_vol)

    def y_price(val: float) -> float:
        return chart_y1 - (val / y_scale_max) * (chart_y1 - chart_y0)

    grid_lines = []
    for step in range(5):
        frac = step / 4.0
        gy = chart_y1 - frac * (chart_y1 - chart_y0)
        tick_val = int(round(frac * y_scale_max))
        grid_lines.append(
            f'<line x1="{chart_x0}" y1="{gy:.1f}" x2="{chart_x1}" y2="{gy:.1f}" stroke="{THEME["grid"]}" stroke-width="1" stroke-dasharray="3,4"/>'
            f'<text x="872" y="{gy + 4:.1f}" text-anchor="end" fill="{THEME["dim"]}" font-family="{FONT_MONO}" font-size="10">{tick_val}</text>'
        )

    candle_elems = []
    vol_elems = []
    n = len(candles)
    slot_w = (chart_x1 - chart_x0) / max(1, n)
    body_w = min(18.0, slot_w * 0.56)

    for i, c in enumerate(candles):
        cx = chart_x0 + (i + 0.5) * slot_w
        if has_activity:
            color = THEME["green"] if c["bullish"] else THEME["red"]
            y_hi = y_price(c["high"])
            y_lo = y_price(c["low"])
            y_op = y_price(c["open"])
            y_cl = y_price(c["close"])
            top = min(y_op, y_cl)
            bot = max(y_op, y_cl)
            bh = max(2.5, bot - top)
            candle_elems.append(
                f'<line x1="{cx:.1f}" y1="{y_hi:.1f}" x2="{cx:.1f}" y2="{y_lo:.1f}" stroke="{color}" stroke-width="1.6"/>'
                f'<rect x="{cx - body_w / 2:.1f}" y="{top:.1f}" width="{body_w:.1f}" height="{bh:.1f}" rx="1.5" fill="{color}"/>'
            )
            vh = max(3.0, (c["volume"] / vol_scale_max) * (vol_y1 - vol_y0)) if c["volume"] > 0 else 2.5
            vfill = THEME["green"] if (i == n - 1 and c["volume"] > 0) else THEME["volume"]
            vop = "0.7" if (i == n - 1 and c["volume"] > 0) else "0.85"
            vol_elems.append(
                f'<rect x="{cx - body_w / 2:.1f}" y="{vol_y1 - vh:.1f}" width="{body_w:.1f}" height="{vh:.1f}" rx="1.5" fill="{vfill}" opacity="{vop}"/>'
            )
        else:
            candle_elems.append(
                f'<line x1="{cx:.1f}" y1="{chart_y1 - 8}" x2="{cx:.1f}" y2="{chart_y1 - 2}" stroke="#2A3544" stroke-width="1.4"/>'
                f'<rect x="{cx - body_w / 2:.1f}" y="{chart_y1 - 6}" width="{body_w:.1f}" height="2" rx="1" fill="#3B4859"/>'
            )
            vol_elems.append(
                f'<rect x="{cx - body_w / 2:.1f}" y="{vol_y1 - 3}" width="{body_w:.1f}" height="3" rx="1" fill="#1E2733"/>'
            )

    empty_banner = ""
    if not has_activity:
        empty_banner = (
            f'<rect x="195" y="132" width="460" height="36" rx="8" fill="#0D1117" stroke="{THEME["border"]}" stroke-width="1"/>'
            f'<circle cx="217" cy="150" r="4" fill="{THEME["yellow"]}"/>'
            f'<text x="432" y="154" text-anchor="middle" fill="{THEME["muted"]}" font-family="{FONT_MONO}" font-size="11">AWAITING CONTRIBUTION DATA (0 IN LAST 26W)  ·  AUTO-SYNCS ON PUSH</text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 368" width="100%" role="img" aria-label="26-Week GitHub Activity Candlestick Chart">
  <defs>
    <linearGradient id="scanGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{THEME["green"]}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{THEME["green"]}" stop-opacity="0.18"/>
      <stop offset="100%" stop-color="{THEME["green"]}" stop-opacity="0"/>
    </linearGradient>
    <style>
      @keyframes scanMove {{
        0% {{ transform: translateX(-180px); }}
        100% {{ transform: translateX(850px); }}
      }}
      .scanner {{ animation: scanMove 6s linear infinite; }}
    </style>
    <clipPath id="chartClip">
      <rect x="{chart_x0}" y="{chart_y0}" width="{chart_x1 - chart_x0}" height="{vol_y1 - chart_y0}"/>
    </clipPath>
  </defs>

  <rect x="1" y="1" width="898" height="366" rx="14" fill="{THEME["card"]}" stroke="{THEME["border"]}" stroke-width="1.2"/>

  <text x="28" y="31" fill="{THEME["green"]}" font-family="{FONT_MONO}" font-size="11" font-weight="700" letter-spacing="1.1">▲ MARKET ACTIVITY  ·  26-WEEK CANDLESTICK</text>
  <text x="28" y="48" fill="{THEME["muted"]}" font-family="{FONT_MONO}" font-size="10.5">price = rolling 30-day contributions  ·  volume = weekly contributions</text>

  <rect x="612" y="21" width="8" height="8" rx="2" fill="{THEME["green"]}"/>
  <text x="625" y="29" fill="{THEME["muted"]}" font-family="{FONT_MONO}" font-size="10">Up</text>
  <rect x="660" y="21" width="8" height="8" rx="2" fill="{THEME["red"]}"/>
  <text x="673" y="29" fill="{THEME["muted"]}" font-family="{FONT_MONO}" font-size="10">Down</text>
  <rect x="716" y="21" width="8" height="8" rx="2" fill="{THEME["volume"]}"/>
  <text x="729" y="29" fill="{THEME["muted"]}" font-family="{FONT_MONO}" font-size="10">Volume</text>
  <text x="872" y="29" text-anchor="end" fill="{THEME["dim"]}" font-family="{FONT_MONO}" font-size="10">@{esc(gh["username"])}</text>

  <g clip-path="url(#chartClip)">
    <rect x="0" y="{chart_y0}" width="180" height="{vol_y1 - chart_y0}" fill="url(#scanGrad)" class="scanner"/>
  </g>

  {"".join(grid_lines)}
  <line x1="{chart_x0}" y1="{vol_y1}" x2="{chart_x1}" y2="{vol_y1}" stroke="{THEME["border"]}" stroke-width="1"/>
  {"".join(candle_elems)}
  {"".join(vol_elems)}
  {empty_banner}

  <line x1="28" y1="328" x2="872" y2="328" stroke="{THEME["border"]}" stroke-width="0.8"/>
  <text x="28" y="348" fill="{THEME["muted"]}" font-family="{FONT_MONO}" font-size="10.5">volume = contributions per week · last 26 weeks</text>
  <text x="872" y="348" text-anchor="end" fill="{THEME["dim"]}" font-family="{FONT_SANS}" font-size="10.5">Not financial advice: visualizes GitHub contribution activity, not real stock prices.</text>
</svg>
'''


def build_ticker_svg(cfg: dict[str, Any], gh: dict[str, Any]) -> str:
    """Render Section C: Animated Horizontal Live Ticker Tape SVG (900x48)."""
    ticker = cfg.get("ticker_symbol") or f"${gh['username'].upper()}"
    top_langs = (
        " · ".join(k.upper() for k, _ in sorted(gh["lang_bytes"].items(), key=lambda x: x[1], reverse=True)[:4])
        if gh["lang_bytes"]
        else "TS · PY · JS · SQL"
    )
    top_repo = (
        f"{gh['repos'][0]['name'].upper()} ★{gh['repos'][0]['stars']}"
        if gh["repos"]
        else "AWAITING FIRST REPO"
    )
    status = (cfg.get("status") or "BUILDING").upper()

    segments = [
        (ticker, THEME["text"]),
        (f"CONTR (1Y) {gh['total_contributions']:,}", THEME["green"]),
        (f"REPOS {gh['public_repos']}", THEME["blue"]),
        (f"STARS ★ {gh['total_stars']:,}", THEME["yellow"]),
        (f"FOLLOWERS {gh['followers']:,}", THEME["text"]),
        (f"LANGS {top_langs}", THEME["muted"]),
        (f"HOLDING {top_repo}", THEME["green"] if gh["repos"] else THEME["muted"]),
        (f"STATUS ● {status}", THEME["green"]),
    ]

    def render_sequence(start_x: float) -> tuple[str, float]:
        x = start_x
        parts: list[str] = []
        for idx, (label, color) in enumerate(segments):
            parts.append(
                f'<text x="{x:.1f}" y="28.5" fill="{color}" font-family="{FONT_MONO}" font-size="11.5" font-weight="700">{esc(label)}</text>'
            )
            x += len(label) * 7.1 + 18
            parts.append(
                f'<text x="{x:.1f}" y="28.5" fill="#2D3748" font-family="{FONT_MONO}" font-size="11.5">│</text>'
            )
            x += 22
        return "".join(parts), x - start_x

    seq1, seq_w = render_sequence(0)
    seq2, _ = render_sequence(seq_w)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 48" width="100%" role="img" aria-label="Live GitHub Stats Ticker Tape">
  <defs>
    <clipPath id="tapeClip">
      <rect x="92" y="4" width="796" height="40"/>
    </clipPath>
    <linearGradient id="rightFade" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{THEME["card"]}" stop-opacity="0"/>
      <stop offset="100%" stop-color="{THEME["card"]}" stop-opacity="1"/>
    </linearGradient>
    <style>
      @keyframes marquee {{
        0% {{ transform: translateX(0px); }}
        100% {{ transform: translateX(-{seq_w:.1f}px); }}
      }}
      @keyframes livePulse {{
        0%, 100% {{ opacity: 1; }}
        50% {{ opacity: 0.3; }}
      }}
      .track {{ animation: marquee 28s linear infinite; }}
      .live-dot {{ animation: livePulse 1.8s ease-in-out infinite; }}
    </style>
  </defs>

  <rect x="1" y="1" width="898" height="46" rx="10" fill="{THEME["card"]}" stroke="{THEME["border"]}" stroke-width="1.2"/>

  <g clip-path="url(#tapeClip)">
    <g transform="translate(100, 0)">
      <g class="track">
        {seq1}
        {seq2}
      </g>
    </g>
  </g>

  <rect x="836" y="3" width="54" height="42" rx="8" fill="url(#rightFade)"/>
  <rect x="6" y="6" width="80" height="36" rx="7" fill="{THEME["bg"]}" stroke="{THEME["border"]}" stroke-width="1"/>
  <circle cx="22" cy="24" r="4" fill="{THEME["green"]}" class="live-dot"/>
  <text x="33" y="28" fill="{THEME["green"]}" font-family="{FONT_MONO}" font-size="11" font-weight="700" letter-spacing="0.8">LIVE</text>
</svg>
'''


def build_company_profile_svg(cfg: dict[str, Any], gh: dict[str, Any], avatar_uri: str) -> str:
    """Render Section D: Company Profile / About Me SVG (900x286)."""
    display_name = gh.get("name") or cfg.get("display_name") or gh["username"]
    role = cfg.get("role") or "[Your Developer Role]"
    location = gh.get("location") or cfg.get("location") or "[Your City, Country]"
    cp = cfg.get("company_profile", {})

    intro_lines = wrap_lines(
        gh.get("bio") or cp.get("introduction") or "Software developer focused on modern engineering.",
        max_chars=74,
        max_lines=2,
    )
    interests = wrap_lines(cp.get("interests", "Web Engineering, Automation"), max_chars=40, max_lines=1)[0]
    learning = wrap_lines(cp.get("learning_journey", "[Add current learning focus]"), max_chars=40, max_lines=1)[0]
    goals = wrap_lines(cp.get("goals", "[Add developer goals]"), max_chars=40, max_lines=1)[0]
    motto = wrap_lines(cp.get("motto", "\"Ship clean code.\""), max_chars=40, max_lines=1)[0]

    avatar_markup = (
        f'<image href="{avatar_uri}" x="748" y="34" width="116" height="116" clip-path="url(#cpAvatarClip)" preserveAspectRatio="xMidYMid slice"/>'
        if avatar_uri
        else f'<circle cx="806" cy="92" r="58" fill="#162233"/>'
    )

    intro_svg = "".join(
        f'<text x="28" y="{98 + idx * 20}" fill="#C9D1D9" font-family="{FONT_SANS}" font-size="13.5">{esc(line)}</text>'
        for idx, line in enumerate(intro_lines)
    )

    cards = [
        (28, 136, "PROGRAMMING INTERESTS", interests, THEME["blue"]),
        (378, 136, "CURRENT LEARNING", learning, THEME["yellow"]),
        (28, 194, "DEVELOPER GOALS", goals, THEME["green"]),
        (378, 194, "PERSONAL MOTTO", motto, THEME["purple"]),
    ]
    card_elems = []
    for cx, cy, label, val, accent in cards:
        card_elems.append(
            f'<rect x="{cx}" y="{cy}" width="336" height="48" rx="8" fill="{THEME["bg"]}" stroke="{THEME["border"]}" stroke-width="1"/>'
            f'<rect x="{cx}" y="{cy + 10}" width="3" height="28" rx="1.5" fill="{accent}"/>'
            f'<text x="{cx + 14}" y="{cy + 19}" fill="{THEME["muted"]}" font-family="{FONT_MONO}" font-size="9.5" font-weight="700" letter-spacing="0.7">{esc(label)}</text>'
            f'<text x="{cx + 14}" y="{cy + 37}" fill="{THEME["text"]}" font-family="{FONT_SANS}" font-size="12">{esc(val)}</text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 286" width="100%" role="img" aria-label="Company Profile - About Me">
  <defs>
    <clipPath id="cpAvatarClip">
      <circle cx="806" cy="92" r="58"/>
    </clipPath>
  </defs>

  <rect x="1" y="1" width="898" height="284" rx="14" fill="{THEME["card"]}" stroke="{THEME["border"]}" stroke-width="1.2"/>
  <text x="28" y="32" fill="{THEME["green"]}" font-family="{FONT_MONO}" font-size="11" font-weight="700" letter-spacing="1.1">▲ COMPANY PROFILE  ·  DEVELOPER OVERVIEW</text>

  <text x="28" y="68" fill="{THEME["text"]}" font-family="{FONT_SANS}" font-size="26" font-weight="800" letter-spacing="-0.4">{esc(display_name)}</text>
  <text x="{38 + len(display_name) * 14.5:.1f}" y="67" fill="{THEME["muted"]}" font-family="{FONT_MONO}" font-size="12">@{esc(gh["username"])} · {esc(role)}</text>

  {intro_svg}
  {"".join(card_elems)}

  {avatar_markup}
  <circle cx="806" cy="92" r="58" fill="none" stroke="{THEME["green"]}" stroke-width="2.5"/>
  <rect x="748" y="162" width="116" height="24" rx="12" fill="#0F291E" stroke="#1E5C3E" stroke-width="1"/>
  <text x="806" y="178" text-anchor="middle" fill="{THEME["green"]}" font-family="{FONT_MONO}" font-size="10" font-weight="700">{esc(cfg.get("status", "BUILDING").upper())}</text>

  <line x1="28" y1="254" x2="872" y2="254" stroke="{THEME["border"]}" stroke-width="0.8"/>
  <text x="28" y="272" fill="{THEME["muted"]}" font-family="{FONT_MONO}" font-size="11">{esc(location)}  ·  {gh["followers"]:,} followers  ·  {gh["public_repos"]} repositories  ·  ★ {gh["total_stars"]:,} stars</text>
  <text x="872" y="272" text-anchor="end" fill="{THEME["dim"]}" font-family="{FONT_MONO}" font-size="10.5">EXCHANGE: GITHUB</text>
</svg>
'''


def build_tech_stack_svg(cfg: dict[str, Any], gh: dict[str, Any]) -> str:
    """Render Section F: Sector Allocation / Tech Stack SVG (900x284)."""
    categories = cfg.get("tech_stack", {}).get("categories", [])
    use_gh_langs = cfg.get("tech_stack", {}).get("use_github_languages_when_available", True)

    rows: list[dict[str, Any]] = []
    if use_gh_langs and gh["lang_bytes"]:
        total_bytes = sum(gh["lang_bytes"].values()) or 1
        top_langs = sorted(gh["lang_bytes"].items(), key=lambda x: x[1], reverse=True)[:5]
        palette = [THEME["blue"], THEME["yellow"], THEME["green"], THEME["purple"], THEME["red"]]
        for idx, (lname, size) in enumerate(top_langs):
            pct = round((size / total_bytes) * 100.0, 1)
            rows.append(
                {
                    "name": lname,
                    "items": f"{size / 1024:.1f} KB across public repos",
                    "color": LANG_COLORS.get(lname, palette[idx % len(palette)]),
                    "percentage": pct,
                }
            )
        subtitle = "CALCULATED FROM PUBLIC GITHUB REPOSITORY BYTES"
    else:
        for cat in categories[:5]:
            rows.append(
                {
                    "name": cat["name"],
                    "items": cat.get("items", ""),
                    "color": cat.get("color", THEME["blue"]),
                    "percentage": cat.get("percentage"),
                }
            )
        subtitle = "SKILL CATEGORIES  ·  PERCENTAGES UNSET (NO FABRICATED METRICS)"

    row_elems = []
    bar_x = 240
    bar_w = 370
    for idx, row in enumerate(rows):
        ry = 68 + idx * 41
        pct = row["percentage"]
        color = row["color"]

        if pct is not None:
            fill_w = max(8.0, (float(pct) / 100.0) * bar_w)
            bar_svg = (
                f'<rect x="{bar_x}" y="{ry}" width="{bar_w}" height="12" rx="6" fill="#1C2430"/>'
                f'<rect x="{bar_x}" y="{ry}" width="{fill_w:.1f}" height="12" rx="6" fill="{color}" class="bar-anim"/>'
            )
            right_label = f'<text x="872" y="{ry + 10}" text-anchor="end" fill="{THEME["text"]}" font-family="{FONT_MONO}" font-size="12.5" font-weight="700">{pct:.0f}%</text>'
            sub_info = f'<text x="626" y="{ry + 10}" fill="{THEME["muted"]}" font-family="{FONT_MONO}" font-size="10.5">{esc(row["items"][:28])}</text>'
        else:
            # Category indicator mode without fabricated percentage
            bar_svg = (
                f'<rect x="{bar_x}" y="{ry}" width="{bar_w}" height="12" rx="6" fill="#18202B" stroke="#252D38" stroke-width="0.8"/>'
                f'<rect x="{bar_x + 2}" y="{ry + 2}" width="{bar_w - 4}" height="8" rx="4" fill="{color}" opacity="0.22"/>'
                f'<rect x="{bar_x + 2}" y="{ry + 2}" width="84" height="8" rx="4" fill="{color}" opacity="0.85" class="scan-pill"/>'
            )
            sub_info = f'<text x="626" y="{ry + 10}" fill="{THEME["muted"]}" font-family="{FONT_MONO}" font-size="10.5">{esc(row["items"][:34])}</text>'
            right_label = ""

        row_elems.append(
            f'<rect x="28" y="{ry - 1}" width="14" height="14" rx="3.5" fill="{color}"/>'
            f'<text x="50" y="{ry + 10.5}" fill="{THEME["text"]}" font-family="{FONT_SANS}" font-size="13" font-weight="600">{esc(row["name"])}</text>'
            f'{bar_svg}{sub_info}{right_label}'
        )

    height = 76 + len(rows) * 41
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 {height}" width="100%" role="img" aria-label="Sector Allocation - Tech Stack">
  <defs>
    <style>
      @keyframes growBar {{
        from {{ transform: scaleX(0); }}
        to {{ transform: scaleX(1); }}
      }}
      @keyframes slideIndicator {{
        0%, 100% {{ transform: translateX(0px); }}
        50% {{ transform: translateX(282px); }}
      }}
      .bar-anim {{ transform-origin: {bar_x}px 0; animation: growBar 1.1s cubic-bezier(0.22, 1, 0.36, 1) forwards; }}
      .scan-pill {{ animation: slideIndicator 4.5s ease-in-out infinite; }}
    </style>
  </defs>

  <rect x="1" y="1" width="898" height="{height - 2}" rx="14" fill="{THEME["card"]}" stroke="{THEME["border"]}" stroke-width="1.2"/>
  <text x="28" y="34" fill="{THEME["green"]}" font-family="{FONT_MONO}" font-size="11" font-weight="700" letter-spacing="1.1">▲ SECTOR ALLOCATION  ·  TECH STACK</text>
  <text x="872" y="34" text-anchor="end" fill="{THEME["dim"]}" font-family="{FONT_MONO}" font-size="10">{esc(subtitle)}</text>
  {"".join(row_elems)}
</svg>
'''


def build_contribution_svg(gh: dict[str, Any]) -> str:
    """Render Section G: 26-Week Contribution Activity Heatmap SVG (900x226)."""
    days = gh["days"]
    last_182 = days[-182:]
    while len(last_182) < 182:
        last_182.insert(0, {"date": "", "level": 0, "count": 0})

    cells = []
    start_x, start_y = 54, 54
    step = 20
    for idx, day in enumerate(last_182):
        col = idx // 7
        row = idx % 7
        cx = start_x + col * step
        cy = start_y + row * step
        lvl = min(4, max(0, int(day["level"])))
        fill = LEVEL_COLORS[lvl]
        stroke = "#232A35" if lvl == 0 else "none"
        cells.append(
            f'<rect x="{cx}" y="{cy}" width="15" height="15" rx="3" fill="{fill}" stroke="{stroke}" stroke-width="0.8"/>'
        )

    day_labels = [(1, "Mon"), (3, "Wed"), (5, "Fri")]
    y_labels = "".join(
        f'<text x="28" y="{start_y + r * step + 11}" fill="{THEME["dim"]}" font-family="{FONT_MONO}" font-size="9.5">{lbl}</text>'
        for r, lbl in day_labels
    )

    legend = []
    lx = 92
    for lvl in range(5):
        legend.append(
            f'<rect x="{lx}" y="198" width="11" height="11" rx="2.5" fill="{LEVEL_COLORS[lvl]}" stroke="#232A35" stroke-width="0.6"/>'
        )
        lx += 15

    date_start = last_182[0]["date"] or "—"
    date_end = last_182[-1]["date"] or "—"

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 226" width="100%" role="img" aria-label="GitHub Contribution Activity Heatmap">
  <rect x="1" y="1" width="898" height="224" rx="14" fill="{THEME["card"]}" stroke="{THEME["border"]}" stroke-width="1.2"/>
  <text x="28" y="32" fill="{THEME["green"]}" font-family="{FONT_MONO}" font-size="11" font-weight="700" letter-spacing="1.1">▲ VOLUME  ·  26 WEEKS CONTRIBUTION HEATMAP</text>

  {y_labels}
  {"".join(cells)}

  <text x="54" y="207" fill="{THEME["dim"]}" font-family="{FONT_MONO}" font-size="10">Less</text>
  {"".join(legend)}
  <text x="{lx + 4}" y="207" fill="{THEME["dim"]}" font-family="{FONT_MONO}" font-size="10">More</text>
  <text x="569" y="207" text-anchor="end" fill="{THEME["dim"]}" font-family="{FONT_MONO}" font-size="10">{esc(date_start)} → {esc(date_end)}</text>

  <line x1="600" y1="42" x2="600" y2="206" stroke="{THEME["border"]}" stroke-width="1"/>

  <text x="626" y="68" fill="{THEME["muted"]}" font-family="{FONT_MONO}" font-size="10" letter-spacing="0.8">CURRENT STREAK</text>
  <text x="626" y="94" fill="{THEME["text"]}" font-family="{FONT_MONO}" font-size="22" font-weight="800">{gh["current_streak"]} days</text>

  <text x="626" y="124" fill="{THEME["muted"]}" font-family="{FONT_MONO}" font-size="10" letter-spacing="0.8">LONGEST STREAK</text>
  <text x="626" y="150" fill="{THEME["text"]}" font-family="{FONT_MONO}" font-size="22" font-weight="800">{gh["longest_streak"]} days</text>

  <text x="626" y="180" fill="{THEME["muted"]}" font-family="{FONT_MONO}" font-size="10" letter-spacing="0.8">TOTAL CONTRIBUTIONS (1Y)</text>
  <text x="626" y="206" fill="{THEME["green"]}" font-family="{FONT_MONO}" font-size="22" font-weight="800">{gh["total_contributions"]:,}</text>
</svg>
'''


def build_social_buttons() -> None:
    """Create crisp SVG icon pill buttons for the Contact footer."""
    SOCIAL_DIR.mkdir(parents=True, exist_ok=True)
    buttons = [
        (
            "github.svg",
            "GITHUB",
            THEME["text"],
            '<path fill-rule="evenodd" d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"/>',
        ),
        (
            "email.svg",
            "EMAIL",
            THEME["green"],
            '<path d="M1.5 3h13A1.5 1.5 0 0116 4.5v7A1.5 1.5 0 0114.5 13h-13A1.5 1.5 0 010 11.5v-7A1.5 1.5 0 011.5 3zm0 1.4l6.5 4.2 6.5-4.2v-.15L8 8.2 1.5 4.25v.15z"/>',
        ),
        (
            "linkedin.svg",
            "LINKEDIN",
            THEME["blue"],
            '<path d="M14.2 0H1.8C.8 0 0 .8 0 1.8v12.4c0 1 .8 1.8 1.8 1.8h12.4c1 0 1.8-.8 1.8-1.8V1.8c0-1-.8-1.8-1.8-1.8zM4.8 13.5H2.4V6h2.4v7.5zM3.6 5C2.8 5 2.2 4.4 2.2 3.6c0-.8.6-1.4 1.4-1.4.8 0 1.4.6 1.4 1.4 0 .8-.6 1.4-1.4 1.4zm9.9 8.5h-2.4V9.7c0-.9 0-2.1-1.3-2.1-1.3 0-1.5 1-1.5 2v3.9H6V6h2.3v1h.1c.3-.6 1.1-1.3 2.3-1.3 2.4 0 2.8 1.6 2.8 3.7v4.1z"/>',
        ),
        (
            "portfolio.svg",
            "PORTFOLIO",
            THEME["yellow"],
            '<path d="M8 0a8 8 0 100 16A8 8 0 008 0zm5.9 6.5h-2.5a12.4 12.4 0 00-1.2-4 6.5 6.5 0 013.7 4zM8 1.6c.8 1 1.4 2.8 1.7 4.9H6.3c.3-2.1.9-3.9 1.7-4.9zM1.6 9.5a6.4 6.4 0 010-3h2.8a14.4 14.4 0 000 3H1.6zm.5 1.5h2.5a12.4 12.4 0 001.2 4 6.5 6.5 0 01-3.7-4zm2.5-6H2.1a6.5 6.5 0 013.7-4 12.4 12.4 0 00-1.2 4zM8 14.4c-.8-1-1.4-2.8-1.7-4.9h3.4c-.3 2.1-.9 3.9-1.7 4.9zm2-6.4H6a13 13 0 010-2h4a13 13 0 010 2zm.2 6.5a12.4 12.4 0 001.2-4h2.5a6.5 6.5 0 01-3.7 4zm1.4-5a14.4 14.4 0 000-3h2.8a6.4 6.4 0 010 3h-2.8z"/>',
        ),
        (
            "x.svg",
            "X / SOCIAL",
            THEME["muted"],
            '<path d="M12.6.75h2.454l-5.36 6.142L16 15.25h-4.937l-3.867-5.07-4.425 5.07H.316l5.733-6.57L0 .75h5.063l3.495 4.633L12.601.75zm-.86 13.028h1.36L4.323 2.145H2.865l8.875 11.633z"/>',
        ),
    ]
    for filename, label, accent, icon_path in buttons:
        svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 156 38" width="156" height="38" role="img" aria-label="{esc(label)}">
  <rect x="1" y="1" width="154" height="36" rx="9" fill="{THEME["card"]}" stroke="{THEME["border"]}" stroke-width="1.2"/>
  <g transform="translate(16, 11)" fill="{accent}">{icon_path}</g>
  <text x="42" y="23.5" fill="{THEME["text"]}" font-family="{FONT_MONO}" font-size="11.5" font-weight="700" letter-spacing="0.5">{esc(label)}</text>
</svg>
'''
        (SOCIAL_DIR / filename).write_text(svg, encoding="utf-8")


def build_status_badges() -> None:
    """Create status pill SVG badges for the Holdings table."""
    BADGES_DIR.mkdir(parents=True, exist_ok=True)
    specs = [
        ("active.svg", "▲ ACTIVE", THEME["green"], "#0F291E", "#1E5C3E"),
        ("completed.svg", "● COMPLETED", THEME["blue"], "#132238", "#26456E"),
        ("in-dev.svg", "◆ IN DEVELOPMENT", THEME["yellow"], "#2A2310", "#5C4B1B"),
    ]
    for fname, label, fg, bg, border in specs:
        w = max(92, len(label) * 7 + 22)
        svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} 22" width="{w}" height="22" role="img" aria-label="{esc(label)}">
  <rect x="0.5" y="0.5" width="{w - 1}" height="21" rx="6" fill="{bg}" stroke="{border}" stroke-width="1"/>
  <text x="{w / 2:.1f}" y="14.5" text-anchor="middle" fill="{fg}" font-family="{FONT_MONO}" font-size="9.5" font-weight="700">{esc(label)}</text>
</svg>
'''
        (BADGES_DIR / fname).write_text(svg, encoding="utf-8")


def infer_repo_status(repo: dict[str, Any]) -> tuple[str, str]:
    """Infer a project's status badge file from its activity and metadata."""
    if repo.get("archived"):
        return "./assets/badges/completed.svg", "COMPLETED"
    pushed_at = repo.get("pushed_at")
    if pushed_at:
        try:
            pushed_dt = dt.datetime.fromisoformat(pushed_at.replace("Z", "+00:00"))
            age_days = (dt.datetime.now(dt.timezone.utc) - pushed_dt).days
            if age_days <= 45:
                return "./assets/badges/active.svg", "ACTIVE"
            if age_days <= 180:
                return "./assets/badges/in-dev.svg", "IN DEVELOPMENT"
        except ValueError:
            pass
    return "./assets/badges/completed.svg", "COMPLETED"


def build_readme(cfg: dict[str, Any], gh: dict[str, Any]) -> str:
    """Render README.md integrating all SVG panels, Holdings table, and Contact bar."""
    repos = gh["repos"][:6]
    if repos:
        holding_rows = []
        for r in repos:
            badge_src, badge_alt = infer_repo_status(r)
            desc = r["description"].replace("|", "\\|")
            if len(desc) > 72:
                desc = desc[:69].rstrip() + "..."
            holding_rows.append(
                f'| [**`{r["name"]}`**]({r["url"]}) '
                f'| `{r["language"]}` '
                f'| `★ {r["stars"]:,}` '
                f'| ![{badge_alt}]({badge_src}) '
                f'| {desc} |'
            )
        holdings_table = "\n".join(holding_rows)
    else:
        holdings_table = (
            f'| [**`[your-featured-repo]`**](https://github.com/{gh["username"]}?tab=repositories) '
            f'| `—` '
            f'| `★ 0` '
            f'| ![IN DEVELOPMENT](./assets/badges/in-dev.svg) '
            f'| No public repositories detected yet for `@{gh["username"]}`. Push a repo or run the GitHub Action to populate holdings automatically. |'
        )

    contact = cfg.get("contact", {})
    gh_url = contact.get("github") or f"https://github.com/{gh['username']}"
    email = contact.get("email") or ""
    linkedin = contact.get("linkedin") or ""
    portfolio = contact.get("portfolio") or ""
    x_url = contact.get("x_twitter") or ""

    contact_links = [
        f'<a href="{esc(gh_url)}"><img src="./assets/social/github.svg" alt="GitHub" height="36" /></a>'
    ]
    if email:
        contact_links.append(
            f'<a href="mailto:{esc(email)}"><img src="./assets/social/email.svg" alt="Email" height="36" /></a>'
        )
    if linkedin:
        contact_links.append(
            f'<a href="{esc(linkedin)}"><img src="./assets/social/linkedin.svg" alt="LinkedIn" height="36" /></a>'
        )
    if portfolio:
        contact_links.append(
            f'<a href="{esc(portfolio)}"><img src="./assets/social/portfolio.svg" alt="Portfolio" height="36" /></a>'
        )
    if x_url:
        contact_links.append(
            f'<a href="{esc(x_url)}"><img src="./assets/social/x.svg" alt="X / Social" height="36" /></a>'
        )

    contact_block = "\n  ".join(contact_links)

    return f'''<div align="center">

<a href="https://github.com/{esc(gh["username"])}">
  <img src="./assets/profile-banner.svg" alt="{esc(cfg.get("ticker_symbol", "$RAZOR404"))} Profile Banner" width="100%" />
</a>

<br/>

<img src="./assets/stock-chart.svg" alt="26-Week GitHub Activity Candlestick Chart" width="100%" />

<br/>

<img src="./assets/ticker.svg" alt="Live GitHub Ticker Tape" width="100%" />

<br/>

<img src="./assets/company-profile.svg" alt="Developer Company Profile" width="100%" />

</div>

<br/>

### `▲ HOLDINGS · FEATURED PROJECTS`

| PROJECT | TECHNOLOGY | STARS | STATUS | DESCRIPTION |
| :--- | :---: | :---: | :---: | :--- |
{holdings_table}

<br/>

<div align="center">

<img src="./assets/tech-stack.svg" alt="Sector Allocation - Tech Stack" width="100%" />

<br/>

<img src="./assets/contribution.svg" alt="26-Week Contribution Activity Heatmap" width="100%" />

<br/>

### `▲ CONNECT WITH ME`

<p align="center">
  {contact_block}
</p>

<br/>

<sub>Auto-updated via <a href="./.github/workflows/update-dashboard.yml">GitHub Actions</a> · Data sourced live from GitHub for <strong>@{esc(gh["username"])}</strong></sub>

</div>
'''


def main() -> None:
    """Entry point: gather GitHub data, render SVGs, and write README.md."""
    cfg = load_config()
    username = os.environ.get("GH_USERNAME") or cfg.get("github_username") or "Razor404"
    gh = collect_github_data(username)
    avatar_uri = get_avatar_data_uri(gh.get("avatar_url"))
    market = build_weekly_candles(gh["days"])

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    (ASSETS_DIR / "profile-banner.svg").write_text(
        build_profile_banner_svg(cfg, gh, market, avatar_uri), encoding="utf-8"
    )
    (ASSETS_DIR / "stock-chart.svg").write_text(
        build_stock_chart_svg(gh, market), encoding="utf-8"
    )
    (ASSETS_DIR / "ticker.svg").write_text(
        build_ticker_svg(cfg, gh), encoding="utf-8"
    )
    (ASSETS_DIR / "company-profile.svg").write_text(
        build_company_profile_svg(cfg, gh, avatar_uri), encoding="utf-8"
    )
    (ASSETS_DIR / "tech-stack.svg").write_text(
        build_tech_stack_svg(cfg, gh), encoding="utf-8"
    )
    (ASSETS_DIR / "contribution.svg").write_text(
        build_contribution_svg(gh), encoding="utf-8"
    )
    build_social_buttons()
    build_status_badges()

    (ROOT / "README.md").write_text(build_readme(cfg, gh), encoding="utf-8")
    print(f"Generated dashboard for @{gh['username']} (repos={gh['public_repos']}, contribs_1y={gh['total_contributions']})")


if __name__ == "__main__":
    main()
