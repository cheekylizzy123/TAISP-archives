"""Telegram -> opportunity feed. Reads new posts of OUR public channel through a bot and turns each into a DRAFT that
an admin approves (telegram_page.py). Nothing here reaches the public feed without publish().

- Polling only (Bot API getUpdates, no webhook). Telegram keeps updates for ~24 h, so sync at least daily
  (scripts/telegram_sync.py, hourly is best). Reading with an offset makes Telegram forget the older updates, so only ONE
  place may sync with the bot's token.
- Drafts: one JSON file per post, data/telegram/drafts/<channel>-<message_id>.json, never read by the public pages:
  {channel, message_id, status, title, details, text, links, deadline, post_url, posted_at, edited_at, slug, sample}
  status: pending (in the queue) | published | rejected | edited (published, then the post was edited upstream).
  Only these fields are kept: no author names or any other user data.
- data/telegram/state.json: the offset (last update_id + 1), saved only after the drafts are on disk.
- Mock mode (no TELEGRAM_BOT_TOKEN, or USE_MOCK=true): the updates come from data/mock/telegram_updates.json.
- The token is part of every request URL, and requests puts URLs in its error messages: never log an exception's text.
"""
import contextlib
import json
import logging
import os
import re
from datetime import date, datetime, timedelta, timezone

import requests
from dotenv import load_dotenv

import opportunities
from datalock import LOCK, write_json
from exhibits import ROOT

load_dotenv(ROOT / ".env")
log = logging.getLogger("telegram_feed")

DATA_DIR = ROOT / "data" / "telegram"
MOCK_FILE = ROOT / "data" / "mock" / "telegram_updates.json"
MOCK_CHANNEL = "taisp_sample_channel"
TIMEOUT = 10
SGT = timezone(timedelta(hours=8))
# After a quiet week Telegram restarts update ids at a random number, so an old offset could skip real posts. By then
# every older update has expired anyway, so an offset older than this is ignored.
OFFSET_MAX_AGE = timedelta(days=3)


def use_mock():
    return not os.getenv("TELEGRAM_BOT_TOKEN", "").strip() or os.getenv("USE_MOCK", "").strip().lower() == "true"


def channel():
    """The channel's username without @ or t.me/ (lower case), "" if not set."""
    if use_mock():
        return MOCK_CHANNEL
    raw = re.sub(r"^(https?://)?(t\.me/(s/)?)?@?", "", os.getenv("TELEGRAM_CHANNEL", "").strip(), flags=re.I)
    return raw.strip("/").lower()


@contextlib.contextmanager
def _locked():
    """datalock's lock covers the app's threads; the file lock also covers the sync script (a separate process)."""
    with LOCK:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with open(DATA_DIR / ".lock", "w") as f:
            try:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX)
            except ImportError:  # Windows: threads only
                pass
            yield


# ---------------------------------------------------------------- reading updates

def _offset():
    """The stored offset, or None if there's none (or it's too old to trust)."""
    try:
        s = json.loads((DATA_DIR / "state.json").read_text(encoding="utf-8"))
        s = s["mock" if use_mock() else "live"]
        if not use_mock() and datetime.now(timezone.utc) - datetime.fromisoformat(s["saved_at"]) > OFFSET_MAX_AGE:
            return None
        return int(s["offset"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _save_offset(value):
    path = DATA_DIR / "state.json"
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    state["mock" if use_mock() else "live"] = {"offset": value, "saved_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    write_json(path, state, trailing_newline=True)


def _fetch():
    """(updates, error). error is a short message that never contains the token."""
    offset = _offset()
    if use_mock():
        updates = json.loads(MOCK_FILE.read_text(encoding="utf-8"))["result"]
        return [u for u in updates if offset is None or u["update_id"] >= offset], None
    if not channel():
        return [], "TELEGRAM_CHANNEL is not set"
    params = {"allowed_updates": json.dumps(["channel_post", "edited_channel_post"]), "timeout": 0}
    if offset is not None:
        params["offset"] = offset
    try:
        r = requests.get(f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN'].strip()}/getUpdates",
                         params=params, timeout=TIMEOUT)
        body = r.json()
        if body.get("ok"):
            return body["result"], None
        error = f"Telegram answered {r.status_code}: {str(body.get('description', ''))[:120]}"
    except requests.RequestException as e:
        error = f"couldn't reach Telegram ({type(e).__name__})"
    except (ValueError, KeyError, AttributeError):
        error = "Telegram sent an unreadable answer"
    return [], error


def fetch_updates():
    """New updates since the stored offset. Never raises: on any problem it logs a short message and returns []."""
    updates, error = _fetch()
    if error:
        log.warning("Telegram sync: %s", error)
    return updates


# ---------------------------------------------------------------- parsing a post

def _title(text):
    line = next((x.strip() for x in text.splitlines() if x.strip()), "")
    if len(line) <= 80:
        return line
    cut = line[:79]
    return (cut.rsplit(" ", 1)[0] if " " in cut[40:] else cut).rstrip(" ,;:-") + "…"


def _details(text):
    """The first line after the title that says something (not just a link): a starting point for the card's one-liner."""
    lines = [x.strip() for x in text.splitlines() if x.strip()][1:]
    return next((x[:160] for x in lines if not re.match(r"^https?://\S+$", x)), "")


def _links(msg, text):
    """URLs from the post's entities. Entity offsets count UTF-16 units (an emoji is 2), not Python characters."""
    raw, out = text.encode("utf-16-le"), []
    for e in msg.get("entities") or msg.get("caption_entities") or []:
        if e.get("type") == "text_link":
            url = e.get("url", "")
        elif e.get("type") == "url":
            url = raw[e["offset"] * 2:(e["offset"] + e["length"]) * 2].decode("utf-16-le", "ignore")
            url = url if "://" in url else "https://" + url
        else:
            continue
        if re.match(r"https?://", url, re.I) and url not in out:
            out.append(url)
    return out


_MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
_MON = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_DATES = [(re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b"), "ymd"),
          (re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b"), "dmy"),
          (re.compile(rf"(?<![\d–-])(?<![–-]\s)\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{_MON}(?:,?\s+(\d{{4}}))?\b", re.I), "dMy"),
          (re.compile(rf"\b{_MON}\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?!\s*[–-]\s*\d)(?:,?\s+(\d{{4}}))?", re.I), "Mdy")]
_CUE = re.compile(r"\b(deadline|clos(?:es?|ing)|due|last day|(?:apply|register|sign[ -]?up|submit|rsvp)\b[^\n]{0,40}?\b(?:by|before))\b", re.I)


def _to_date(kind, g, posted):
    """A date, or None when it isn't certain."""
    if kind == "ymd":
        y, m, d = map(int, g)
    elif kind == "dmy":
        d, m, y = map(int, g)
        if m <= 12 and d <= 12 and d != m:
            return None  # 05/01 could be 5 Jan or May 1
    else:
        d, mon, y = (g[0], g[1], g[2]) if kind == "dMy" else (g[1], g[0], g[2])
        d, m = int(d), _MONTHS[mon[:3].lower()]
    try:
        if y:
            found = date(int(y), m, d)
        else:  # no year: the next such date, if it's reasonably soon
            found = date(posted.year, m, d)
            if found < posted:
                found = date(posted.year + 1, m, d)
            if (found - posted).days > 240:
                return None
    except ValueError:
        return None
    return found if found >= posted else None


def _deadline(text, posted):
    """Best effort: a date in the same sentence as "deadline", "closes", "apply by"... Exactly one, or "" (admin fills it)."""
    found = set()
    for part in re.split(r"[\n;|]|[.!?]\s+(?=[A-Z])", text):
        cue = _CUE.search(part)
        if not cue:
            continue
        for rx, kind in _DATES:
            for m in rx.finditer(part, cue.start()):
                found.add(_to_date(kind, m.groups(), posted))
    return found.pop().isoformat() if len(found) == 1 and None not in found else ""


def parse_post(msg):
    """A draft's content from a channel post, or None if it has no text (a lone photo, "pinned a message"...)."""
    text = (msg.get("text") or msg.get("caption") or "").strip("\n")
    if not text.strip():
        return None
    posted = datetime.fromtimestamp(msg["date"], timezone.utc)
    name = msg["chat"]["username"]
    raw = msg.get("text") or msg.get("caption")  # entity offsets refer to the untrimmed text
    return {"channel": name.lower(), "message_id": int(msg["message_id"]), "title": _title(text), "details": _details(text),
            "text": text, "links": _links(msg, raw), "deadline": _deadline(text, posted.astimezone(SGT).date()),
            "post_url": f"https://t.me/{name}/{int(msg['message_id'])}", "posted_at": posted.isoformat(),
            "edited_at": datetime.fromtimestamp(msg["edit_date"], timezone.utc).isoformat() if msg.get("edit_date") else ""}


# ---------------------------------------------------------------- drafts

def _path(chan, message_id):
    return DATA_DIR / "drafts" / f"{chan}-{int(message_id)}.json"


def _load(chan, message_id):
    p = _path(chan, message_id)
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


def _save(d):
    p = _path(d["channel"], d["message_id"])
    p.parent.mkdir(parents=True, exist_ok=True)
    write_json(p, d, trailing_newline=True)


def key(d):
    return f"{d['channel']}-{d['message_id']}"


def post_ref(url):
    """(channel, message_id) of a t.me post link (any spelling: t.me/s/..., ?single, capitals), or None."""
    m = re.match(r"^(?:https?://)?(?:www\.)?(?:t|telegram)\.me/(?:s/)?([A-Za-z0-9_]{4,32})/(\d+)(?:[/?#].*)?$", str(url or "").strip())
    return (m[1].lower(), int(m[2])) if m else None


def feed_item(ref):
    """The feed's opportunity made from this post, or None."""
    return next((o for o in opportunities.list_all() if ref and post_ref(o.get("telegram_post_url")) == ref), None)


def _apply(update):
    """Store one update. Returns "new", "updated" or None (ignored)."""
    edit = "edited_channel_post" in update
    msg = update.get("edited_channel_post") or update.get("channel_post") or {}
    if not channel() or str((msg.get("chat") or {}).get("username", "")).lower() != channel():
        return None
    post = parse_post(msg)
    if post is None:
        return None
    ref = (post["channel"], post["message_id"])
    old, live = _load(*ref), feed_item(ref)
    if old is None:
        if live and not edit:  # already added by hand with its link
            _save(post | {"status": "published", "slug": live["slug"], "sample": use_mock()})
            return None
        _save(post | {"status": "edited" if live else "pending", "slug": live["slug"] if live else "", "sample": use_mock()})
        return "updated" if live else "new"
    if not edit or old["status"] == "rejected":
        return None
    if old["status"] == "pending":
        _save(old | post)
        return "updated"
    if not live:  # published, then deleted from the feed: nothing to review
        return None
    _save(old | post | {"status": "edited"})  # the feed card itself is not touched
    return "updated"


def sync():
    """Read new posts into drafts. Returns {"new": n, "updated": n, "error": message or None}."""
    updates, error = _fetch()
    if error:
        log.warning("Telegram sync: %s", error)
    out = {"new": 0, "updated": 0, "error": error}
    if not updates:
        return out
    with _locked():
        done = _offset()  # someone else may have synced the same updates meanwhile
        for u in updates:
            if done is not None and u["update_id"] < done:
                continue
            try:
                what = _apply(u)
            except (KeyError, TypeError, ValueError) as e:  # one odd post must not block the ones after it
                log.warning("Telegram sync: skipped an unreadable post (%s)", type(e).__name__)
                continue
            if what:
                out[what] += 1
        _save_offset(max([u["update_id"] + 1 for u in updates] + [done or 0]))
    return out


def queue():
    """What needs the admin: pending drafts and edited-upstream posts whose card is still in the feed, newest post first."""
    drafts = [json.loads(p.read_text(encoding="utf-8")) for p in (DATA_DIR / "drafts").glob("*.json")]
    out = [d for d in drafts if d["status"] == "pending"
           or (d["status"] == "edited" and opportunities.get(d["slug"]))]
    return sorted(out, key=lambda d: d["posted_at"], reverse=True)


class DraftError(Exception):
    pass


def _current(d, statuses):
    """The draft as it is now, if it's still what the admin was looking at."""
    now = _load(d["channel"], d["message_id"])
    if not now or now["status"] not in statuses:
        raise DraftError("Someone already dealt with this draft.")
    if now.get("edited_at") != d.get("edited_at"):
        raise DraftError("The post was edited meanwhile. Check the new text below.")
    return now


def publish(d, fields):
    """Approve: add the draft to the feed, or (edited upstream) update its card. fields: title, details, kind,
    difficulty, tracks, closes, url."""
    with _locked():
        now = _current(d, ("pending", "edited"))
        live = feed_item((now["channel"], now["message_id"]))
        if now["status"] == "edited":
            if not live:
                raise DraftError("Its card was deleted from the feed.")
            opportunities.save(live | fields)
            slug = live["slug"]
        elif live:
            raise DraftError("This post is already in the feed.")
        else:
            posted = datetime.fromisoformat(now["posted_at"]).astimezone().replace(tzinfo=None)  # the feed uses local time
            slug = opportunities.add(fields | {"posted": posted.isoformat(timespec="minutes"), "source": "telegram",
                                               "telegram_post_url": now["post_url"]})["slug"]
        _save(now | {"status": "published", "slug": slug})


def dismiss(d):
    """Reject a pending draft, or keep the feed card as it is (edited upstream)."""
    with _locked():
        now = _current(d, ("pending", "edited"))
        _save(now | {"status": "rejected" if now["status"] == "pending" else "published"})


def add_by_hand(o):
    """The "Add to feed" form: add o; if it links a post we have a draft of, that draft is settled (no duplicate).
    Raises DraftError if the post is already in the feed."""
    ref = post_ref(o.get("telegram_post_url"))
    with _locked():
        live = feed_item(ref)
        if live:
            raise DraftError(f"That Telegram post is already in the feed as “{live['title']}”.")
        o = opportunities.add(o)
        draft = _load(*ref) if ref else None
        if draft:
            _save(draft | {"status": "published", "slug": o["slug"]})
    return o
