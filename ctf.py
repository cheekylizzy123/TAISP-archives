"""CTF writeups: load and list them. This is the ONLY file that knows where writeups are stored.

Today: one JSON file per writeup in data/ctf/<slug>.json (added through a reviewed pull request, so they live
in git and survive Streamlit Cloud restarts). When the app moves to Supabase, only this file changes: keep
list_writeups() and load_writeup() returning the same dicts and the rest of the app won't notice.

A writeup (every field except slug, competition, title and category is optional):
{
  "slug": "tisc26-level-1-redacted",          # URL id: lowercase letters, digits, dashes
  "competition": "TISC 2026", "year": 2026, "level": 1,
  "title": "REDACTED", "category": "Forensics", "topics": ["PDF redaction"],
  "solvers": ["Name"], "summary": "one line for the card",
  "challenge": "what you were given and what you had to find (your own words)",
  "files": ["challenge-file.pdf"],               # names only, never the organisers' files themselves
  "steps": [{"title": "...", "text": "markdown", "code": "commands + trimmed output", "lang": "bash"}],
  "why": "why the solution worked (the lesson)",
  "tools": ["pdftotext"], "flag": "TISC{...}",   # the flag is shown only behind a Reveal flag button
  "repo_url": "https://github.com/...", "source_url": "https://...",
  "added": "2026-12-12", "sample": true          # sample = demo content, shown with a Sample badge
}
"""
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CTF_DIR = ROOT / "data" / "ctf"

CATEGORIES = ["Web", "Crypto", "Forensics", "Reverse engineering", "Pwn", "OSINT", "Misc"]

# Where "Submit a writeup" points: the GitHub issue form, e.g.
#   https://github.com/<owner>/TAISP-archives/issues/new?template=ctf-writeup.yml
# Set it with the CTF_SUBMIT_URL environment variable (or a top-level CTF_SUBMIT_URL in Streamlit Cloud's secrets).
# Empty = the button shows "coming soon" instead of a link that 404s before the form is on the repo's main branch.
SUBMIT_URL = os.getenv("CTF_SUBMIT_URL", "").strip() if os.getenv("CTF_SUBMIT_URL", "").startswith("https://") else ""

SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
REQUIRED = ("slug", "competition", "title", "category")


def _http(url):
    """Only http(s) links are kept (no javascript: or data: links from a submission)."""
    return url if isinstance(url, str) and url.startswith(("https://", "http://")) else ""


def _str_list(value):
    return [str(x).strip() for x in value if str(x).strip()] if isinstance(value, list) else []


def _clean(raw):
    """A tidy copy of one writeup, or None if it's missing a required field or has a bad slug."""
    if not isinstance(raw, dict) or not all(str(raw.get(k) or "").strip() for k in REQUIRED):
        return None
    if not SLUG_RE.match(str(raw["slug"])):
        return None
    w = {k: str(raw[k]).strip() for k in REQUIRED}
    for k in ("summary", "challenge", "why", "flag", "added"):
        w[k] = str(raw.get(k) or "").strip()
    for k in ("topics", "solvers", "files", "tools"):
        w[k] = _str_list(raw.get(k))
    w["year"] = raw.get("year") if isinstance(raw.get("year"), int) else None
    w["level"] = raw.get("level") if isinstance(raw.get("level"), int) else None
    w["repo_url"], w["source_url"] = _http(raw.get("repo_url")), _http(raw.get("source_url"))
    w["sample"] = bool(raw.get("sample"))
    w["steps"] = [
        {"title": str(s.get("title") or "").strip(), "text": str(s.get("text") or "").strip(),
         "code": str(s.get("code") or "").rstrip(), "lang": str(s.get("lang") or "bash").strip()}
        for s in raw.get("steps") or [] if isinstance(s, dict) and (s.get("text") or s.get("code"))
    ]
    return w


def _read(path):
    try:
        return _clean(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None  # a broken file is skipped instead of breaking the page


def sort_key(w):
    """Newest year first, then competition, then level, then title."""
    return (-(w["year"] or 0), w["competition"].lower(), w["level"] or 999, w["title"].lower())


def list_writeups():
    if not CTF_DIR.is_dir():
        return []
    found = [w for p in CTF_DIR.glob("*.json") if (w := _read(p))]
    return sorted(found, key=sort_key)


def load_writeup(slug):
    if not isinstance(slug, str) or not SLUG_RE.match(slug):
        return None
    path = CTF_DIR / f"{slug}.json"
    return _read(path) if path.is_file() else None


def neighbours(w, writeups=None):
    """The previous and next writeup from the same competition (by level), for the Prev / Next links."""
    same = [x for x in (writeups if writeups is not None else list_writeups()) if x["competition"] == w["competition"]]
    same.sort(key=sort_key)
    i = next((n for n, x in enumerate(same) if x["slug"] == w["slug"]), None)
    if i is None:
        return None, None
    return (same[i - 1] if i > 0 else None), (same[i + 1] if i + 1 < len(same) else None)
