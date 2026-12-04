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
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"
CONFIG_PATH = ROOT / "config.json"

THEME = {
    "bg": "#0D1117",
    "card": "#0B0F14",
    "card_border": "#1E2631",
    "divider": "#18202B",
    "grid": "#18202A",
    "green": "#2ECC71",
    "red": "#FF5252",
    "blue": "#3182CE",
    "yellow": "#F1D75B",
    "purple": "#A371F7",
    "orange": "#E34F26",
    "slate_blue": "#7C93C3",
    "text": "#FFFFFF",
    "text_soft": "#C9D1D9",
    "muted": "#8B949E",
    "dim": "#6E7681",
    "volume": "#3D4654",
    "track": "#27303D",
}

LEVEL_COLORS = {
    0: "#171D26",
    1: "#0E4429",
    2: "#006D32",
    3: "#26A641",
    4: "#39D353",
}

LANG_META = {
    "TypeScript": ("TS", "#3182CE", "#FFFFFF"),
    "JavaScript": ("JS", "#F1D75B", "#0D1117"),
    "Python": ("PY", "#3572A5", "#F1D75B"),
    "Vue": ("V", "#41B883", "#0D1117"),
    "HTML": ("H5", "#E34F26", "#FFFFFF"),
    "CSS": ("CSS", "#2ECC71", "#0D1117"),
    "Markdown": ("MD", "#7C93C3", "#0D1117"),
    "Dockerfile": ("DK", "#2496ED", "#FFFFFF"),
    "Go": ("GO", "#00ADD8", "#0D1117"),
    "Rust": ("RS", "#DEA584", "#0D1117"),
    "Shell": ("SH", "#89E051", "#0D1117"),
    "Other": ("GH", "#30363D", "#C9D1D9"),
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


def format_compact(num: int) -> str:
    """Format counts compactly like 2.3K, 50K, or 343."""
    if num >= 1000:
        val = num / 1000.0
        return f"{val:.0f}K" if val >= 10 or float(f"{val:.1f}").is_integer() else f"{val:.1f}K"
    return str(num)


def lang_badge_svg(lang: str, x: float, y: float, size: float = 18.0) -> str:
    """Render a crisp rounded square language badge icon."""
    code, bg, fg = LANG_META.get(lang, (lang[:2].upper() or "GH", "#30363D", "#E6EDF3"))
    fs = 8.0 if len(code) <= 2 else 6.5
    rx = round(size * 0.22, 1)
    return (
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{size:.1f}" height="{size:.1f}" rx="{rx}" fill="{bg}"/>'
        f'<text x="{x + size / 2:.1f}" y="{y + size * 0.68:.1f}" text-anchor="middle" fill="{fg}" '
        f'font-family="{FONT_MONO}" font-size="{fs}" font-weight="800">{esc(code)}</text>'
    )


def load_config() -> dict[str, Any]:
    """Load user-customizable dashboard metadata from config.json."""
    with CONFIG_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def http_get_json(url: str, token: str | None = None) -> Any:
    """Fetch JSON via HTTP GET with optional Bearer token."""
    headers = {"User-Agent": "R4ZOR404-Stock-Dashboard"}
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
            "User-Agent": "R4ZOR404-Stock-Dashboard",
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_github_graphql(username: str, token: str) -> dict[str, Any] | None:
    """Fetch user profile, contributions, and repositories via GraphQL."""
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
            diskUsage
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
        days = [
            {
                "date": d["date"],
                "count": int(d["contributionCount"]),
                "level": level_map.get(d["contributionLevel"], 0),
            }
            for week in cal["weeks"]
            for d in week["contributionDays"]
        ]
        days.sort(key=lambda x: x["date"])

        repos = []
        lang_bytes: dict[str, int] = {}
        total_stars = 0
        for node in gql_user["repositories"]["nodes"]:
            total_stars += int(node["stargazerCount"])
            primary_lang = (node.get("primaryLanguage") or {}).get("name") or "Other"
            repo_bytes = sum(int(edge["size"]) for edge in node["languages"]["edges"])
            repos.append(
                {
                    "name": node["name"],
                    "description": node["description"] or "",
                    "url": node["url"],
                    "stars": int(node["stargazerCount"]),
                    "forks": int(node["forkCount"]),
                    "size_kb": int(node.get("diskUsage") or round(repo_bytes / 1024)),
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
            "company": gql_user.get("company"),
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

    user_json: dict[str, Any] = {
        "login": username,
        "name": None,
        "bio": None,
        "location": None,
        "company": None,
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
                    "description": r.get("description") or "",
                    "url": r["html_url"],
                    "stars": int(r.get("stargazers_count", 0)),
                    "forks": int(r.get("forks_count", 0)),
                    "size_kb": int(r.get("size", 0)),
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
    try:
        req = urllib.request.Request(
            f"https://github.com/users/{username}/contributions",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        raw_html = urllib.request.urlopen(req, timeout=15).read().decode("utf-8")
        total_contributions, days = parse_public_contributions_html(raw_html)
    except Exception:
        pass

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
        "company": user_json.get("company"),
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

    tail = padded[-30 * 7 :]
    weekly_totals: list[int] = []
    weekly_peaks: list[int] = []
    for i in range(0, len(tail), 7):
        chunk = tail[i : i + 7]
        if len(chunk) == 7:
            weekly_totals.append(sum(d["count"] for d in chunk))
            weekly_peaks.append(max(d["count"] for d in chunk))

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


def is_repo_active(repo: dict[str, Any]) -> bool:
    """Return True if repository has recent activity within 45 days."""
    if repo.get("archived"):
        return False
    pushed_at = repo.get("pushed_at")
    if not pushed_at:
        return False
    try:
        pushed_dt = dt.datetime.fromisoformat(pushed_at.replace("Z", "+00:00"))
        return (dt.datetime.now(dt.timezone.utc) - pushed_dt).days <= 45
    except ValueError:
        return False


def build_hero_ticker_svg(
    cfg: dict[str, Any], gh: dict[str, Any], market: dict[str, Any], avatar_uri: str
) -> str:
    """Render Image 1 Top Hero: Header + 26W Candlestick + Volume + Ticker Tape (900x474)."""
    ticker = cfg.get("ticker_symbol") or f"${gh['username'].upper()}"
    display_name = gh.get("name") or cfg.get("display_name") or gh["username"]
    top_lang = (
        sorted(gh["lang_bytes"].items(), key=lambda x: x[1], reverse=True)[0][0]
        if gh["lang_bytes"]
        else "Python"
    )
    sector_label = f"SECTOR · {top_lang.upper()}"
    sector_x = 84 + len(ticker) * 19.5 + 18
    sector_w = max(144, len(sector_label) * 7.2 + 44)

    price_val = f"${market['last_30_days']:,.2f}"
    pct = market["pct_change"]
    if pct > 0:
        delta_text = f"▲ {pct:.1f}% · 4 weeks"
        delta_color = THEME["green"]
    elif pct < 0:
        delta_text = f"▼ {abs(pct):.1f}% · 4 weeks"
        delta_color = THEME["red"]
    else:
        delta_text = "— 0.0% · 4 weeks"
        delta_color = THEME["muted"]

    avatar_markup = (
        f'<image href="{avatar_uri}" x="24" y="22" width="46" height="46" clip-path="url(#heroAvatar)" preserveAspectRatio="xMidYMid slice"/>'
        if avatar_uri
        else f'<circle cx="47" cy="45" r="23" fill="#162233"/>'
    )

    candles = market["candles"]
    max_price = max((c["high"] for c in candles), default=0.0)
    max_vol = max((c["volume"] for c in candles), default=0)
    y_scale_max = max(4.0, math.ceil(max_price * 1.15)) if max_price > 0 else 10.0
    vol_scale_max = max(2, max_vol)

    chart_x0, chart_x1 = 24, 876
    chart_y0, chart_y1 = 104, 298
    vol_y0, vol_y1 = 318, 376

    def y_price(val: float) -> float:
        return chart_y1 - (val / y_scale_max) * (chart_y1 - chart_y0)

    grid_lines = []
    for step in range(6):
        gy = chart_y0 + (step / 5.0) * (chart_y1 - chart_y0)
        grid_lines.append(
            f'<line x1="{chart_x0}" y1="{gy:.1f}" x2="{chart_x1}" y2="{gy:.1f}" stroke="{THEME["grid"]}" stroke-width="1"/>'
        )

    candle_elems = []
    vol_elems = []
    n = len(candles)
    slot_w = (chart_x1 - chart_x0) / max(1, n)
    body_w = min(21.0, slot_w * 0.6)

    for i, c in enumerate(candles):
        cx = chart_x0 + (i + 0.5) * slot_w
        if c["high"] > 0 or c["open"] > 0 or c["close"] > 0:
            color = THEME["green"] if c["bullish"] else THEME["red"]
            y_hi = y_price(c["high"])
            y_lo = y_price(c["low"])
            y_op = y_price(c["open"])
            y_cl = y_price(c["close"])
            top = min(y_op, y_cl)
            bot = max(y_op, y_cl)
            bh = max(3.5, bot - top)
            candle_elems.append(
                f'<line x1="{cx:.1f}" y1="{y_hi:.1f}" x2="{cx:.1f}" y2="{y_lo:.1f}" stroke="{color}" stroke-width="1.6"/>'
                f'<rect x="{cx - body_w / 2:.1f}" y="{top:.1f}" width="{body_w:.1f}" height="{bh:.1f}" rx="1" fill="{color}"/>'
            )
        else:
            candle_elems.append(
                f'<rect x="{cx - body_w / 2:.1f}" y="{chart_y1 - 2}" width="{body_w:.1f}" height="2" rx="1" fill="#232B36"/>'
            )

        vh = max(3.0, (c["volume"] / vol_scale_max) * (vol_y1 - vol_y0)) if c["volume"] > 0 else 3.0
        v_op = "0.95" if c["volume"] > 0 else "0.45"
        vol_elems.append(
            f'<rect x="{cx - body_w / 2:.1f}" y="{vol_y1 - vh:.1f}" width="{body_w:.1f}" height="{vh:.1f}" rx="1" fill="{THEME["volume"]}" opacity="{v_op}"/>'
        )

    # Ticker tape items matching screenshot style: [ICON] REPO_NAME ★STARS ▲/■
    tape_items: list[tuple[str, str, str, str, str]] = []
    for r in gh["repos"][:6]:
        active = is_repo_active(r)
        arrow = "▲" if active else "■"
        acolor = THEME["green"] if active else THEME["muted"]
        tape_items.append((r["language"], r["name"].upper(), f"★{format_compact(r['stars'])}", arrow, acolor))
    for lname, size in sorted(gh["lang_bytes"].items(), key=lambda x: x[1], reverse=True)[:3]:
        total_b = sum(gh["lang_bytes"].values()) or 1
        pct_l = round((size / total_b) * 100)
        tape_items.append((lname, lname.upper(), f"{pct_l}%", "▲", THEME["green"]))
    if not tape_items:
        tape_items.append(("Other", gh["username"].upper(), f"★{gh['total_stars']}", "▲", THEME["green"]))

    def render_tape(start_x: float) -> tuple[str, float]:
        x = start_x
        parts: list[str] = []
        for lang, name, stat, arrow, acolor in tape_items:
            parts.append(lang_badge_svg(lang, x, 430, 14))
            x += 20
            label = f"{name}  {stat}"
            parts.append(
                f'<text x="{x:.1f}" y="441" fill="{THEME["text_soft"]}" font-family="{FONT_MONO}" font-size="11.5" font-weight="700">{esc(label)}</text>'
            )
            x += len(label) * 7.1 + 6
            parts.append(
                f'<text x="{x:.1f}" y="441" fill="{acolor}" font-family="{FONT_MONO}" font-size="10.5">{arrow}</text>'
            )
            x += 34
        return "".join(parts), x - start_x

    seq1, seq_w = render_tape(0)
    seq2, _ = render_tape(seq_w)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 474" width="100%" role="img" aria-label="{esc(ticker)} Stock Ticker Hero">
  <defs>
    <radialGradient id="topGlow" cx="50%" cy="0%" r="75%">
      <stop offset="0%" stop-color="#143322" stop-opacity="0.72"/>
      <stop offset="55%" stop-color="#0D1614" stop-opacity="0.35"/>
      <stop offset="100%" stop-color="{THEME["bg"]}" stop-opacity="0"/>
    </radialGradient>
    <clipPath id="heroAvatar">
      <circle cx="47" cy="45" r="23"/>
    </clipPath>
    <clipPath id="tapeViewport">
      <rect x="30" y="416" width="840" height="42" rx="6"/>
    </clipPath>
    <linearGradient id="tapeFadeL" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#080C10" stop-opacity="1"/>
      <stop offset="100%" stop-color="#080C10" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="tapeFadeR" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#080C10" stop-opacity="0"/>
      <stop offset="100%" stop-color="#080C10" stop-opacity="1"/>
    </linearGradient>
    <style>
      @keyframes tickerLoop {{
        0% {{ transform: translateX(0px); }}
        100% {{ transform: translateX(-{seq_w:.1f}px); }}
      }}
      .ticker-track {{ animation: tickerLoop 26s linear infinite; }}
    </style>
  </defs>

  <rect x="0" y="0" width="900" height="474" fill="{THEME["bg"]}"/>
  <rect x="0" y="0" width="900" height="240" fill="url(#topGlow)"/>

  {avatar_markup}
  <circle cx="47" cy="45" r="23" fill="none" stroke="{THEME["green"]}" stroke-width="2"/>

  <text x="84" y="48" fill="{THEME["text"]}" font-family="{FONT_SANS}" font-size="28" font-weight="800" letter-spacing="-0.5">{esc(ticker)}</text>

  <rect x="{sector_x:.1f}" y="27" width="{sector_w:.1f}" height="24" rx="12" fill="#132234" stroke="#223854" stroke-width="1"/>
  {lang_badge_svg(top_lang, sector_x + 10, 32, 14)}
  <text x="{sector_x + 30:.1f}" y="42.5" fill="#5D8EC4" font-family="{FONT_MONO}" font-size="10.5" font-weight="700" letter-spacing="0.8">{esc(sector_label)}</text>

  <text x="84" y="70" fill="{THEME["muted"]}" font-family="{FONT_SANS}" font-size="13">{esc(display_name)} · GitHub · price = contributions in the last 30 days</text>

  <text x="876" y="48" text-anchor="end" fill="{THEME["text"]}" font-family="{FONT_SANS}" font-size="31" font-weight="800" letter-spacing="-0.5">{esc(price_val)}</text>
  <text x="876" y="70" text-anchor="end" fill="{delta_color}" font-family="{FONT_MONO}" font-size="12" font-weight="600">{esc(delta_text)}</text>

  {"".join(grid_lines)}
  {"".join(candle_elems)}
  {"".join(vol_elems)}

  <text x="24" y="395" fill="{THEME["dim"]}" font-family="{FONT_MONO}" font-size="11">volume = contributions per week · last 26 weeks</text>
  <text x="876" y="395" text-anchor="end" fill="{THEME["dim"]}" font-family="{FONT_MONO}" font-size="11">github.com/{esc(gh["username"])}</text>

  <rect x="24" y="414" width="852" height="46" rx="8" fill="#080C10" stroke="#18202B" stroke-width="1"/>
  <g clip-path="url(#tapeViewport)">
    <g transform="translate(36, 0)">
      <g class="ticker-track">
        {seq1}
        {seq2}
      </g>
    </g>
  </g>
  <rect x="25" y="416" width="28" height="42" rx="6" fill="url(#tapeFadeL)"/>
  <rect x="846" y="416" width="28" height="42" rx="6" fill="url(#tapeFadeR)"/>
</svg>
'''


def is_placeholder(value: str | None) -> bool:
    """Detect template placeholder values like [City, Country] or your-username."""
    if not value:
        return True
    v = value.strip()
    defaults = {"[City, Country]", "[Developer Role]"}
    return v in defaults or "your-username" in v or "your-portfolio" in v


def build_company_profile_svg(cfg: dict[str, Any], gh: dict[str, Any], avatar_uri: str) -> str:
    """Render Image 1 Middle: Clean Company Profile Card (900x208)."""
    display_name = gh.get("name") or cfg.get("display_name") or gh["username"]
    cp = cfg.get("company_profile", {})
    bio_raw = gh.get("bio") or cfg.get("bio") or cp.get("introduction") or "Building software & developer tools."
    bio_lines = wrap_lines(bio_raw, max_chars=66, max_lines=2)

    meta_parts: list[str] = []
    loc = gh.get("location") or cfg.get("location")
    role = cfg.get("role")
    if not is_placeholder(loc):
        meta_parts.append(str(loc))
    if not is_placeholder(role):
        meta_parts.append(str(role))
    meta_parts.append(f"{gh['followers']:,} followers")
    meta_parts.append(f"{gh['public_repos']} repositories")
    meta_line = " · ".join(meta_parts)

    avatar_markup = (
        f'<image href="{avatar_uri}" x="748" y="70" width="114" height="114" clip-path="url(#cpClip)" preserveAspectRatio="xMidYMid slice"/>'
        if avatar_uri
        else f'<circle cx="805" cy="127" r="57" fill="#162233"/>'
    )

    bio_svg = "".join(
        f'<text x="34" y="{130 + idx * 21}" fill="{THEME["text_soft"]}" font-family="{FONT_SANS}" font-size="14.5">{esc(line)}</text>'
        for idx, line in enumerate(bio_lines)
    )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 208" width="100%" role="img" aria-label="Company Profile">
  <defs>
    <clipPath id="cpClip">
      <circle cx="805" cy="127" r="57"/>
    </clipPath>
  </defs>

  <rect x="1" y="1" width="898" height="206" rx="12" fill="{THEME["card"]}" stroke="{THEME["card_border"]}" stroke-width="1.2"/>
  <text x="34" y="34" fill="{THEME["green"]}" font-family="{FONT_MONO}" font-size="10.5" font-weight="700" letter-spacing="1.8">▲ COMPANY PROFILE</text>
  <line x1="24" y1="52" x2="876" y2="52" stroke="{THEME["divider"]}" stroke-width="1"/>

  <text x="34" y="98" fill="{THEME["text"]}" font-family="{FONT_SANS}" font-size="30" font-weight="800" letter-spacing="-0.6">{esc(display_name)}</text>
  {bio_svg}
  <text x="34" y="182" fill="{THEME["dim"]}" font-family="{FONT_MONO}" font-size="12">{esc(meta_line)}</text>

  {avatar_markup}
  <circle cx="805" cy="127" r="57" fill="none" stroke="{THEME["green"]}" stroke-width="2.5"/>
</svg>
'''


def make_ticker_code(name: str) -> str:
    """Create a clean 5-character stock ticker code from a repo name."""
    cleaned = re.sub(r"[^A-Za-z0-9]", "", name).upper()
    return (cleaned[:5] or "REPO").ljust(5)[:5]


def build_holdings_svg(gh: dict[str, Any]) -> str:
    """Render Image 1 Bottom: Holdings Card (900 x H)."""
    repos = gh["repos"][:6]
    row_h = 48
    top_pad = 54
    height = max(130, top_pad + max(1, len(repos)) * row_h + 10)

    row_elems = []
    if repos:
        for idx, r in enumerate(repos):
            ry = top_pad + idx * row_h
            ticker = make_ticker_code(r["name"])
            active = is_repo_active(r)
            status_txt = "▲ active" if active else "▼ quiet"
            status_col = THEME["green"] if active else THEME["red"]
            vol_txt = f"vol {format_compact(r.get('size_kb', 0))}KB" if r.get("size_kb", 0) > 0 else "vol 0KB"
            stars_txt = f"★ {format_compact(r['stars'])}"

            row_elems.append(
                f'<text x="34" y="{ry + 29}" fill="{THEME["text"]}" font-family="{FONT_MONO}" font-size="12" font-weight="700" letter-spacing="0.5">{esc(ticker)}</text>'
                f'{lang_badge_svg(r["language"], 156, ry + 15, 18)}'
                f'<text x="184" y="{ry + 29}" fill="{THEME["text_soft"]}" font-family="{FONT_SANS}" font-size="13.5">{esc(r["name"])}</text>'
                f'<text x="646" y="{ry + 29}" text-anchor="end" fill="{THEME["dim"]}" font-family="{FONT_MONO}" font-size="11.5">{esc(vol_txt)}</text>'
                f'<text x="752" y="{ry + 29}" text-anchor="end" fill="{THEME["text"]}" font-family="{FONT_MONO}" font-size="12.5" font-weight="700">{esc(stars_txt)}</text>'
                f'<text x="866" y="{ry + 29}" text-anchor="end" fill="{status_col}" font-family="{FONT_MONO}" font-size="12" font-weight="700">{esc(status_txt)}</text>'
            )
            if idx < len(repos) - 1:
                row_elems.append(
                    f'<line x1="24" y1="{ry + row_h}" x2="876" y2="{ry + row_h}" stroke="{THEME["divider"]}" stroke-width="1"/>'
                )
    else:
        row_elems.append(
            f'<text x="450" y="96" text-anchor="middle" fill="{THEME["muted"]}" font-family="{FONT_MONO}" font-size="12">NO PUBLIC REPOSITORIES DETECTED YET FOR @{esc(gh["username"].upper())}</text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 {height}" width="100%" role="img" aria-label="Holdings - Featured Repositories">
  <rect x="1" y="1" width="898" height="{height - 2}" rx="12" fill="{THEME["card"]}" stroke="{THEME["card_border"]}" stroke-width="1.2"/>
  <text x="34" y="34" fill="{THEME["green"]}" font-family="{FONT_MONO}" font-size="10.5" font-weight="700" letter-spacing="1.8">▲ HOLDINGS</text>
  <line x1="24" y1="52" x2="876" y2="52" stroke="{THEME["divider"]}" stroke-width="1"/>
  {"".join(row_elems)}
</svg>
'''


def build_tech_stack_svg(cfg: dict[str, Any], gh: dict[str, Any]) -> str:
    """Render Image 2 Middle: Sector Allocation Card (900 x H)."""
    categories = cfg.get("tech_stack", {}).get("categories", [])
    use_gh_langs = cfg.get("tech_stack", {}).get("use_github_languages_when_available", True)

    rows: list[dict[str, Any]] = []
    if use_gh_langs and gh["lang_bytes"]:
        total_bytes = sum(gh["lang_bytes"].values()) or 1
        top_langs = sorted(gh["lang_bytes"].items(), key=lambda x: x[1], reverse=True)[:5]
        bar_palette = [THEME["blue"], THEME["yellow"], THEME["green"], THEME["slate_blue"], THEME["orange"]]
        for idx, (lname, size) in enumerate(top_langs):
            pct = round((size / total_bytes) * 100.0)
            rows.append(
                {
                    "name": lname,
                    "color": bar_palette[idx % len(bar_palette)],
                    "percentage": pct,
                    "raw_pct": (size / total_bytes) * 100.0,
                }
            )
    else:
        for cat in categories[:5]:
            rows.append(
                {
                    "name": cat["name"],
                    "color": cat.get("color", THEME["blue"]),
                    "percentage": cat.get("percentage"),
                    "raw_pct": float(cat["percentage"]) if cat.get("percentage") is not None else None,
                }
            )

    bar_x = 250
    bar_w = 536
    row_h = 44
    top_pad = 72
    height = top_pad + len(rows) * row_h + 14

    row_elems = []
    for idx, row in enumerate(rows):
        ry = top_pad + idx * row_h
        pct = row["percentage"]
        raw_pct = row["raw_pct"]
        color = row["color"]

        if pct is not None and raw_pct is not None:
            fill_w = max(14.0, (raw_pct / 100.0) * bar_w)
            pct_label = "<1%" if (raw_pct > 0 and pct == 0) else f"{pct}%"
            bar_svg = (
                f'<rect x="{bar_x}" y="{ry + 2}" width="{bar_w}" height="15" rx="7.5" fill="{THEME["track"]}"/>'
                f'<rect x="{bar_x}" y="{ry + 2}" width="{fill_w:.1f}" height="15" rx="7.5" fill="{color}" class="bar-anim"/>'
                f'<text x="866" y="{ry + 14}" text-anchor="end" fill="{THEME["muted"]}" font-family="{FONT_MONO}" font-size="12.5">{esc(pct_label)}</text>'
            )
        else:
            bar_svg = (
                f'<rect x="{bar_x}" y="{ry + 2}" width="{bar_w}" height="15" rx="7.5" fill="{THEME["track"]}"/>'
                f'<rect x="{bar_x}" y="{ry + 2}" width="110" height="15" rx="7.5" fill="{color}" opacity="0.7" class="scan-pill"/>'
                f'<text x="866" y="{ry + 14}" text-anchor="end" fill="{THEME["dim"]}" font-family="{FONT_MONO}" font-size="11">—</text>'
            )

        row_elems.append(
            f'{lang_badge_svg(row["name"], 34, ry, 20)}'
            f'<text x="66" y="{ry + 15}" fill="{THEME["text"]}" font-family="{FONT_SANS}" font-size="14" font-weight="700">{esc(row["name"])}</text>'
            f'{bar_svg}'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 {height}" width="100%" role="img" aria-label="Sector Allocation">
  <defs>
    <style>
      @keyframes growBar {{
        from {{ transform: scaleX(0); }}
        to {{ transform: scaleX(1); }}
      }}
      @keyframes slideIndicator {{
        0%, 100% {{ transform: translateX(0px); }}
        50% {{ transform: translateX({bar_w - 110}px); }}
      }}
      .bar-anim {{ transform-origin: {bar_x}px 0; animation: growBar 1s cubic-bezier(0.22, 1, 0.36, 1) forwards; }}
      .scan-pill {{ animation: slideIndicator 4.5s ease-in-out infinite; }}
    </style>
  </defs>

  <rect x="1" y="1" width="898" height="{height - 2}" rx="12" fill="{THEME["card"]}" stroke="{THEME["card_border"]}" stroke-width="1.2"/>
  <text x="34" y="34" fill="{THEME["green"]}" font-family="{FONT_MONO}" font-size="10.5" font-weight="700" letter-spacing="1.8">▲ SECTOR ALLOCATION</text>
  <line x1="24" y1="52" x2="876" y2="52" stroke="{THEME["divider"]}" stroke-width="1"/>
  {"".join(row_elems)}
</svg>
'''


def build_contribution_svg(gh: dict[str, Any]) -> str:
    """Render Image 2 Bottom: Volume · 26 Weeks Heatmap Card (900x226)."""
    days = gh["days"]
    last_182 = days[-182:]
    while len(last_182) < 182:
        last_182.insert(0, {"date": "", "level": 0, "count": 0})

    cells = []
    start_x, start_y = 34, 72
    step = 17
    for idx, day in enumerate(last_182):
        col = idx // 7
        row = idx % 7
        cx = start_x + col * step
        cy = start_y + row * step
        lvl = min(4, max(0, int(day["level"])))
        fill = LEVEL_COLORS[lvl]
        cells.append(
            f'<rect x="{cx}" y="{cy}" width="13.5" height="13.5" rx="3" fill="{fill}"/>'
        )

    cur_unit = "day" if gh["current_streak"] == 1 else "days"
    best_unit = "day" if gh["longest_streak"] == 1 else "days"

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 226" width="100%" role="img" aria-label="Volume - 26 Weeks Contribution Heatmap">
  <rect x="1" y="1" width="898" height="224" rx="12" fill="{THEME["card"]}" stroke="{THEME["card_border"]}" stroke-width="1.2"/>
  <text x="34" y="34" fill="{THEME["green"]}" font-family="{FONT_MONO}" font-size="10.5" font-weight="700" letter-spacing="1.8">▲ VOLUME · 26 WEEKS</text>
  <line x1="24" y1="52" x2="876" y2="52" stroke="{THEME["divider"]}" stroke-width="1"/>

  {"".join(cells)}

  <text x="536" y="83" fill="{THEME["muted"]}" font-family="{FONT_MONO}" font-size="10" letter-spacing="1.2">UP DAYS IN A ROW</text>
  <text x="536" y="106" fill="{THEME["text"]}" font-family="{FONT_SANS}" font-size="21" font-weight="800">{gh["current_streak"]} {cur_unit}</text>

  <text x="536" y="135" fill="{THEME["muted"]}" font-family="{FONT_MONO}" font-size="10" letter-spacing="1.2">BEST RUN</text>
  <text x="536" y="158" fill="{THEME["text"]}" font-family="{FONT_SANS}" font-size="21" font-weight="800">{gh["longest_streak"]} {best_unit}</text>

  <text x="536" y="187" fill="{THEME["muted"]}" font-family="{FONT_MONO}" font-size="10" letter-spacing="1.2">VOLUME THIS YEAR</text>
  <text x="536" y="210" fill="{THEME["text"]}" font-family="{FONT_SANS}" font-size="21" font-weight="800">{gh["total_contributions"]:,}</text>
</svg>
'''


def build_readme(cfg: dict[str, Any], gh: dict[str, Any]) -> str:
    """Render README.md matching the exact visual hierarchy of the reference images."""
    repos = gh["repos"][:6]
    repo_links = (
        " · ".join(f"[{r['name']}]({r['url']})" for r in repos)
        if repos
        else f"[View Repositories](https://github.com/{gh['username']}?tab=repositories)"
    )

    contact = cfg.get("contact", {})
    footer_links = [f"[GitHub]({contact.get('github') or gh['html_url']})"]
    if not is_placeholder(contact.get("portfolio")):
        footer_links.append(f"[Website]({contact['portfolio']})")
    if not is_placeholder(contact.get("linkedin")):
        footer_links.append(f"[LinkedIn]({contact['linkedin']})")
    if not is_placeholder(contact.get("email")):
        footer_links.append(f"[Email](mailto:{contact['email']})")
    if not is_placeholder(contact.get("x_twitter")):
        footer_links.append(f"[X]({contact['x_twitter']})")

    footer_row = " · ".join(footer_links)

    return f'''<img src="./assets/hero-ticker.svg" alt="{esc(cfg.get("ticker_symbol", "$R4ZOR404"))} Stock Ticker" width="100%" />

<sub>Not financial advice: the price is my contributions in the last 30 days.</sub>

<img src="./assets/company-profile.svg" alt="Company Profile" width="100%" />

<img src="./assets/holdings.svg" alt="Holdings" width="100%" />

{repo_links}

<img src="./assets/tech-stack.svg" alt="Sector Allocation" width="100%" />

<img src="./assets/contribution.svg" alt="Volume · 26 Weeks" width="100%" />

{footer_row}

<sub>Stock Ticker · @{esc(gh["username"])} · Auto-updated via <a href="./.github/workflows/update-dashboard.yml">GitHub Actions</a></sub>
'''


def main() -> None:
    """Entry point: gather GitHub data, render SVGs, and write README.md."""
    cfg = load_config()
    username = os.environ.get("GH_USERNAME") or cfg.get("github_username") or "R4ZOR404"
    gh = collect_github_data(username)
    avatar_uri = get_avatar_data_uri(gh.get("avatar_url"))
    market = build_weekly_candles(gh["days"])

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    # Remove legacy unused SVGs from earlier layout if present
    for legacy in ["profile-banner.svg", "stock-chart.svg", "ticker.svg"]:
        legacy_path = ASSETS_DIR / legacy
        if legacy_path.exists():
            legacy_path.unlink()

    (ASSETS_DIR / "hero-ticker.svg").write_text(
        build_hero_ticker_svg(cfg, gh, market, avatar_uri), encoding="utf-8"
    )
    (ASSETS_DIR / "company-profile.svg").write_text(
        build_company_profile_svg(cfg, gh, avatar_uri), encoding="utf-8"
    )
    (ASSETS_DIR / "holdings.svg").write_text(
        build_holdings_svg(gh), encoding="utf-8"
    )
    (ASSETS_DIR / "tech-stack.svg").write_text(
        build_tech_stack_svg(cfg, gh), encoding="utf-8"
    )
    (ASSETS_DIR / "contribution.svg").write_text(
        build_contribution_svg(gh), encoding="utf-8"
    )

    (ROOT / "README.md").write_text(build_readme(cfg, gh), encoding="utf-8")
    print(f"Generated reference-matched dashboard for @{gh['username']} (repos={gh['public_repos']}, contribs_1y={gh['total_contributions']})")


if __name__ == "__main__":
    main()
