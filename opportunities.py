"""Opportunity feed: one JSON file per opportunity in data/opportunities/<slug>.json.

{slug, kind: "External"|"TAISP Event", difficulty: "Beginner-friendly"|"Experienced"|"Advanced", tracks: [optional,
 exhibits.TRACKS tags], title, details,
 closes: "YYYY-MM-DD", url, posted (ISO), source: "manual"|"telegram", telegram_post_url}
"""
import json
import re
from datetime import date, datetime, timedelta
from urllib.parse import quote

from datalock import LOCK, write_json
from exhibits import ROOT, TRACKS, norm_tracks  # noqa: F401  (TRACKS: same tag list as exhibits)

OPP_DIR = ROOT / "data" / "opportunities"
KINDS = ["External", "TAISP Event"]
DIFFICULTIES = ["Beginner-friendly", "Experienced", "Advanced"]
# bars filled, bar colour, light tint behind the dark label
_DIFF_STYLE = {"Beginner-friendly": (1, "#2f7d5b", "#e2f1e9"), "Experienced": (2, "#b4532a", "#f9e5da"),
               "Advanced": (3, "#8c1d40", "#f5dde5")}


def kind(o):
    """Only two types: TAISP Event, or External for everything else (older files may say HACKATHON etc.)."""
    return "TAISP Event" if str(o.get("kind", "")).strip().lower() == "taisp event" else "External"


def difficulty(o):
    """One of DIFFICULTIES, or None if the opportunity has none."""
    d = str(o.get("difficulty", "")).strip().lower()
    return next((x for x in DIFFICULTIES if x.lower() == d), None)


def _bars_svg(filled, colour):
    bars = "".join(f'<rect x="{1 + i * 5}" y="{9 - i * 4}" width="3.5" height="{4 + i * 4}" rx="1" '
                   f'fill="{colour if i < filled else "none"}" stroke="{colour}" stroke-width="1.2"/>' for i in range(3))
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 14" width="16" height="14">{bars}</svg>'


def difficulty_badge(o):
    """Small badge: signal-bar icon (1/2/3 filled) + label. HTML for st.html (inline SVG goes in as an <img>,
    because st.html strips <svg> tags)."""
    d = difficulty(o)
    if not d:
        return ""
    filled, colour, tint = _DIFF_STYLE[d]
    src = "data:image/svg+xml;utf8," + quote(_bars_svg(filled, colour))
    return (f'<span class="diff" style="background:{tint};border-color:{colour}">'
            f'<img src="{src}" alt="" width="16" height="14">{d}</span>')


def tracks(o):
    """The opportunity's track tags (optional; same list as exhibits)."""
    return norm_tracks(o.get("tracks"))


def _closes(o):
    try:
        return date.fromisoformat(o.get("closes", ""))
    except ValueError:
        return None


def list_all():
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(OPP_DIR.glob("*.json"))]


def list_open(today=None):
    """Not yet closed, soonest closing first (no closing date = last)."""
    today = today or date.today()
    old = (today - timedelta(days=60)).isoformat()  # a Telegram post without a clear deadline leaves after 60 days
    items = [o for o in list_all() if (_closes(o) >= today if _closes(o) else o.get("source") != "telegram" or o.get("posted", "") >= old)]
    return sorted(items, key=lambda o: (_closes(o) is None, _closes(o) or date.max, o.get("title", "")))


def get(slug):
    return next((o for o in list_all() if o.get("slug") == slug), None)


def save(o):
    with LOCK:
        OPP_DIR.mkdir(parents=True, exist_ok=True)
        write_json(OPP_DIR / f"{o['slug']}.json", o, trailing_newline=True)


def add(o):
    """Save a new opportunity under a free slug made from its title. Returns it with the slug."""
    base = re.sub(r"[^a-z0-9]+", "-", o["title"].lower()).strip("-")[:48] or "opportunity"
    with LOCK:
        slug, i = base, 2
        while (OPP_DIR / f"{slug}.json").exists():
            slug, i = f"{base}-{i}", i + 1
        o = {"slug": slug} | o
        save(o)
    return o


def closes_label(o):
    d = _closes(o)
    return d.strftime("%-d %b") if d else ""


def closes_parts(o):
    """("12", "DEC") for the card's date block; ("–", "") if there's no date."""
    d = _closes(o)
    return (str(d.day), d.strftime("%b").upper()) if d else ("–", "")


def ago(iso, now=None):
    """'3 days ago' style label for an ISO timestamp."""
    try:
        t = datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return ""
    secs = ((now or datetime.now()) - t).total_seconds()
    for unit, n in (("day", 86400), ("hour", 3600), ("minute", 60)):
        if secs >= n:
            k = int(secs // n)
            return f"{k} {unit}{'s' if k != 1 else ''} ago"
    return "just now"
