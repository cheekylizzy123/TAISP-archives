"""Telegram -> opportunity feed. Reads new posts of the public channel (EventSonar, used with the owner's permission). Event posts go straight into the
feed (AUTO_PUBLISH); anything that looks like an ad is held as a draft for an admin (telegram_page.py), see is_event().
With AUTO_PUBLISH = False every post waits for an admin.

- SOURCE = "web" (default): read the channel's public page https://t.me/s/<channel> (its ~20 newest posts). No token
  needed, works however the posts are made, any number of places may sync. An edit = the text changed since last time.
  Sync hourly (scripts/telegram_sync.py) so no post scrolls off the page between syncs.
- SOURCE = "bot": the Bot API (getUpdates with a stored offset, no webhook). Dec 2026: the bot, an admin of the channel,
  received none of the new posts, so it isn't used. Telegram keeps updates ~24 h and hands each out once (ONE consumer).
- Drafts: one JSON file per post, data/telegram/drafts/<channel>-<message_id>.json, never read by the public pages:
  {channel, message_id, status, title, details, text, links, deadline, difficulty, tracks, kind, event, post_url, posted_at, edited_at, slug, sample,
   auto (published without an admin)}
  status: pending (in the queue) | published | rejected | closed (deadline already passed) | edited (published, then the post was edited upstream).
  Only these fields are kept: no author names or any other user data.
- data/telegram/state.json: the offset (last update_id + 1), saved only after the drafts are on disk.
- Mock mode (no TELEGRAM_BOT_TOKEN, or USE_MOCK=true): the updates come from data/mock/telegram_updates.json.
- The token is part of every request URL, and requests puts URLs in its error messages: never log an exception's text.
"""
import contextlib
import threading
import time
import json
import logging
import os
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone

from html.parser import HTMLParser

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
SOURCE = "web"  # "web": the channel's public page; "bot": the Bot API (see above)
AUTO_PUBLISH = True  # False: every post waits in Telegram drafts for an admin
TIMEOUT = 10
SGT = timezone(timedelta(hours=8))
# After a quiet week Telegram restarts update ids at a random number, so an old offset could skip real posts. By then
# every older update has expired anyway, so an offset older than this is ignored.
OFFSET_MAX_AGE = timedelta(days=3)


def use_mock():
    if os.getenv("USE_MOCK", "").strip().lower() == "true" or not _configured_channel():
        return True
    return SOURCE == "bot" and not os.getenv("TELEGRAM_BOT_TOKEN", "").strip()


def _configured_channel():
    raw = re.sub(r"^(https?://)?(t\.me/(s/)?)?@?", "", os.getenv("TELEGRAM_CHANNEL", "").strip(), flags=re.I)
    return raw.strip("/").lower()


def channel():
    """The channel's username without @ or t.me/ (lower case), "" if not set."""
    return MOCK_CHANNEL if use_mock() else _configured_channel()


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
    offset = _offset() if SOURCE == "bot" or use_mock() else None
    if use_mock():
        updates = json.loads(MOCK_FILE.read_text(encoding="utf-8"))["result"]
        return [u for u in updates if offset is None or u["update_id"] >= offset], None
    if not channel():
        return [], "TELEGRAM_CHANNEL is not set"
    if SOURCE == "web":
        return _web_posts()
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


class _Page(HTMLParser):
    """Posts on https://t.me/s/<channel>: [{message_id, date (ISO), text, links}]. Emoji are kept, <br> becomes a new line."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.posts, self.cur, self.depth = [], None, 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = (a.get("class") or "").split()
        if "tgme_widget_message" in cls and a.get("data-post"):
            self.cur = {"ref": a["data-post"], "date": "", "text": "", "links": []}
            self.posts.append(self.cur)
        if self.cur is None:
            return
        if tag == "time" and a.get("datetime") and not self.cur["date"]:
            self.cur["date"] = a["datetime"]
        if self.depth:
            if tag == "div":
                self.depth += 1
            elif tag == "br":
                self.cur["text"] += "\n"
            elif tag == "a" and re.match(r"https?://", a.get("href") or "", re.I):
                self.cur["links"].append(a["href"])
        elif tag == "div" and "tgme_widget_message_text" in cls and not self.cur["text"]:
            self.depth = 1

    def handle_endtag(self, tag):
        if self.depth and tag == "div":
            self.depth -= 1

    def handle_data(self, data):
        if self.depth:
            self.cur["text"] += data


def _web_posts():
    """(updates, error) built from the channel's public page, shaped like Bot API channel posts."""
    name = channel()
    try:
        r = requests.get(f"https://t.me/s/{name}", timeout=TIMEOUT, headers={"User-Agent": "Mozilla/5.0 (opportunity feed sync)"})
        r.raise_for_status()
    except requests.RequestException as e:
        return [], f"couldn't load the channel page ({type(e).__name__})"
    page = _Page()
    page.feed(r.text)
    out = []
    for p in page.posts:
        m = re.fullmatch(r"([A-Za-z0-9_]{4,32})/(\d+)", p["ref"])
        if not m or m[1].lower() != name or not p["date"]:
            continue
        links = [x for x in dict.fromkeys(p["links"]) if not re.match(r"https?://(www\.)?t(elegram)?\.me/", x, re.I)]
        out.append({"update_id": int(m[2]), "web": True, "channel_post": {
            "message_id": int(m[2]), "chat": {"username": m[1]}, "text": p["text"].strip(), "links": links,
            "date": int(datetime.fromisoformat(p["date"]).timestamp())}})
    if not out:
        return [], "the channel page showed no posts (is it still public, under the same name?)"
    return out, None


def fetch_updates():
    """New updates since the stored offset. Never raises: on any problem it logs a short message and returns []."""
    updates, error = _fetch()
    if error:
        log.warning("Telegram sync: %s", error)
    return updates


# ---------------------------------------------------------------- parsing a post

def _icon(line):
    """(leading emoji without variation marks, the rest of the line). The channel starts its lines with one."""
    n = 0
    while n < len(line) and unicodedata.category(line[n]) in ("So", "Sk", "Mn", "Cf", "Zs"):
        n += 1
    icon = line[:n].replace("\ufe0f", "").strip()
    return "📅" if icon in ("📆", "🗓") else icon, line[n:].strip()


def _fields(text):
    """The channel's template: {"📅": "submissions Nov 02 - Dec 11, 2026 · ...", "🏷": ..., "": "first plain line"}."""
    out = {}
    for line in [x.strip() for x in text.splitlines() if x.strip()][1:]:
        icon, rest = _icon(line)
        out.setdefault(icon, rest)
    return out


def _title(text):
    line = next((x.strip() for x in text.splitlines() if x.strip()), "")
    line = _icon(line)[1] or line
    if len(line) <= 80:
        return line
    cut = line[:79]
    return (cut.rsplit(" ", 1)[0] if " " in cut[40:] else cut).rstrip(" ,;:-") + "…"


def _details(text):
    """The card's one-liner: the post's description, or else where / prizes / organiser."""
    lines = [x.strip() for x in text.splitlines() if x.strip()][1:]
    plain = next((x for x in lines if not _icon(x)[0] and not re.match(r"^https?://\S+$", x)), "")
    if not plain:
        f = _fields(text)
        where = re.search(r"📍\s*([^·\n]+)", text)
        prize = "" if re.match(r"\D*0\s+in prizes", f.get("🏆", "")) else f.get("🏆", "")
        plain = " · ".join(x for x in (where[1].strip() if where else "", prize, f"by {f['👤']}" if f.get("👤") else "") if x)
    return plain if len(plain) <= 160 else plain[:159].rsplit(" ", 1)[0] + "…"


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


_AD_TAG = re.compile(r"#(?:ad|ads|sponsored|advert\w*)\b|\b(?:sponsored (?:post|message)|advertisement|paid (?:partnership|promotion))\b", re.I)
_AD_WORDS = re.compile(r"\b(?:promo(?:tion)?|discount\w*|coupon|voucher|use code|buy now|order now|shop now|flash sale|limited[- ]time"
                       r"|special offer|free trial|subscribe|cashback|referral)\b|\d\s?% off", re.I)
_EVENT_WORDS = re.compile(r"hackathon|\bhack(?:s|fest|sprint)?\b|buildathon|datathon|ideathon|game jam|\bjam\b|\bctf\b|challenge|competition|workshop", re.I)


def is_event(text, links):
    """Event post (True) or ad / other chatter (False). The channel's event posts always have a 📅 line and a link, so that
    is enough unless the post says it's an ad. Anything else must name an event and a date, and not sound like a sale."""
    if not links or _AD_TAG.search(text):
        return False
    if any(_icon(x.strip())[0] == "📅" for x in text.splitlines()):
        return True
    return bool(_EVENT_WORDS.search(text) and any(rx.search(text) for rx, _ in _DATES) and not _AD_WORDS.search(text))


def _near(d, m, y, posted):
    """A date from the template. Without a year: the closest one, if it's around the time of the post."""
    try:
        if y:
            return date(int(y), m, d)
        found = min((date(posted.year + k, m, d) for k in (-1, 0, 1)), key=lambda x: abs((x - posted).days))
    except ValueError:
        return None
    return found if -60 <= (found - posted).days <= 120 else None


_MD = re.compile(rf"\b{_MON}\s+(\d{{1,2}})\b(?:,?\s+(\d{{4}}))?", re.I)
_DM = re.compile(rf"\b(\d{{1,2}})(?:\s*[–-]\s*\d{{1,2}})?\s+{_MON}(?:,?\s+(\d{{4}}))?", re.I)


def _template_deadline(text, posted):
    """⏰ if there is one; else the end of "📅 submissions ..."; else the (first) day of the event."""
    f = _fields(text)
    clock, cal = f.get("⏰", ""), f.get("📅", "").split("·")[0]
    for part, last in ((clock, False), (cal, "submission" in cal.lower())):
        short = re.search(rf"{_MON}\s+\d{{1,2}}\s*[–-]\s*(\d{{1,2}}),?\s+(\d{{4}})", part, re.I)  # "Dec 08 - 31, 2026"
        if short and last:
            found = _near(int(short[2]), _MONTHS[short[1][:3].lower()], short[3], posted)
            return found.isoformat() if found else ""
        hits = [(int(m[2]), m[1], m[3]) for m in _MD.finditer(part)] or [(int(m[1]), m[2], m[3]) for m in _DM.finditer(part)]
        if hits:
            d, mon, y = hits[-1 if last else 0]
            y = y or next((h[2] for h in hits if h[2]), None)  # "Nov 6 - Nov 8, 2026": the year is only said once
            found = _near(d, _MONTHS[mon[:3].lower()], y, posted)
            return found.isoformat() if found else ""
    return ""


def _difficulty(text):
    """Only what the post says: 🌱 Beginner friendly, ⚡ Some experience helpful. Else "" (the card shows no badge)."""
    f = _fields(text)
    if "🌱" in f or re.search(r"no (?:prior )?experience (?:is )?(?:required|needed)", text, re.I):
        return "Beginner-friendly"
    return "Experienced" if "⚡" in f else ""


_TAGS = {"machine learning/ai": "AI/ML", "databases": "Data", "data": "Data", "cybersecurity": "Cybersecurity", "iot": "Hardware/IoT",
         "robotic process automation": "AI/ML", "robotics": "Hardware/IoT", "hardware": "Hardware/IoT", "web": "Web/App", "mobile": "Web/App",
         "education": "Education", "health": "Health", "sustainability": "Sustainability", "environment": "Sustainability"}


def _tracks(text):
    """The 🏷 tags that match one of our tracks."""
    names = [x.strip().lower() for x in _fields(text).get("🏷", "").split(",")]
    return list(dict.fromkeys(_TAGS[n] for n in names if n in _TAGS))


def parse_post(msg):
    """A draft's content from a channel post, or None if it has no text (a lone photo, "pinned a message"...)."""
    text = (msg.get("text") or msg.get("caption") or "").strip("\n")
    if not text.strip():
        return None
    posted = datetime.fromtimestamp(msg["date"], timezone.utc)
    name = msg["chat"]["username"]
    raw = msg.get("text") or msg.get("caption")  # entity offsets refer to the untrimmed text
    links, day = msg["links"] if "links" in msg else _links(msg, raw), posted.astimezone(SGT).date()
    return {"channel": name.lower(), "message_id": int(msg["message_id"]), "title": _title(text), "details": _details(text),
            "text": text, "links": links,
            "deadline": _template_deadline(text, day) or _deadline(text, day), "difficulty": _difficulty(text), "tracks": _tracks(text),
            "kind": "TAISP Event" if re.search(r"\btaisp\b", text, re.I) else "External", "event": is_event(text, links),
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


def _card(d):
    """The feed card of an automatically published post."""
    return {"kind": d["kind"], "difficulty": d["difficulty"], "title": d["title"], "details": d["details"], "tracks": d["tracks"],
            "closes": d["deadline"], "url": (d["links"] or [""])[0]}


def _new_card(d, fields):
    """Add a draft to the feed; returns the card's slug."""
    posted = datetime.fromisoformat(d["posted_at"]).astimezone().replace(tzinfo=None)  # the feed uses local time
    return opportunities.add(fields | {"posted": posted.isoformat(timespec="minutes"), "source": "telegram",
                                       "telegram_post_url": d["post_url"]})["slug"]


def _auto(d):
    """Publish a new or still pending event post by itself. Returns what happened."""
    if d["deadline"] and d["deadline"] < datetime.now(SGT).date().isoformat():  # already closed: kept, never shown
        _save(d | {"status": "closed"})
        return None
    _save(d | {"status": "published", "slug": _new_card(d, _card(d)), "auto": True})
    return "published"


def _norm(text):
    return re.sub(r"\s+", " ", text or "").strip()


def _apply(update):
    """Store one update. Returns "published", "held" (a draft for the admin), "updated" or None (ignored)."""
    edit = "edited_channel_post" in update
    if update.get("web"):  # the page has no edit events: an edit is a post whose text changed since we stored it
        known = _load(channel(), update["channel_post"]["message_id"])
        if known and _norm(known["text"]) == _norm(update["channel_post"]["text"]):
            return None
        if known:
            edit = True
            update = {"edited_channel_post": dict(update["channel_post"], edit_date=int(datetime.now(timezone.utc).timestamp()))}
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
        d = post | {"status": "edited" if live else "pending", "slug": live["slug"] if live else "", "sample": use_mock()}
        if AUTO_PUBLISH and post["event"] and not live:
            return _auto(d)
        _save(d)
        return "updated" if live else "held"
    if not edit or old["status"] == "rejected":
        return None
    if old["status"] == "pending":
        if AUTO_PUBLISH and post["event"] and not old["event"]:  # held as an ad before, the edit made it an event post
            return _auto(old | post)
        _save(old | post)
        return "updated"
    if not live:  # published, then deleted from the feed: nothing to review
        return None
    if AUTO_PUBLISH and old.get("auto") and old["status"] == "published" and post["event"]:
        was = _card(old)
        if all(live.get(k) == v for k, v in was.items()):  # nobody changed the card since, so it follows the post
            opportunities.save(live | _card(post))
            _save(old | post)
            return "updated"
    _save(old | post | {"status": "edited"})  # an admin decides; the feed card itself is not touched
    return "updated"


def sync():
    """Read new posts into drafts. Returns {"published": n, "held": n, "updated": n, "error": message or None}."""
    updates, error = _fetch()
    if error:
        log.warning("Telegram sync: %s", error)
    out = {"published": 0, "held": 0, "updated": 0, "error": error}
    if not updates:
        return out
    with _locked():
        done = _offset()  # someone else may have synced the same updates meanwhile
        for u in updates:
            if not u.get("web") and done is not None and u["update_id"] < done:
                continue
            try:
                what = _apply(u)
            except (KeyError, TypeError, ValueError) as e:  # one odd post must not block the ones after it
                log.warning("Telegram sync: skipped an unreadable post (%s)", type(e).__name__)
                continue
            if what:
                out[what] += 1
        if not updates[0].get("web"):
            _save_offset(max([u["update_id"] + 1 for u in updates] + [done or 0]))
    return out


AUTO_SYNC_EVERY = 600  # seconds: the website syncs by itself at most this often (sync_in_background)
_bg = {"last": 0.0, "lock": threading.Lock()}


def sync_in_background():
    """Called on page loads: start a sync in a background thread if the last one was over AUTO_SYNC_EVERY ago, so new posts
    reach the feed without anyone clicking. Never in mock mode (it would fill the real feed with samples), never blocks
    the page, never raises. New cards show on the next page load."""
    if use_mock():
        return
    with _bg["lock"]:
        if time.time() - _bg["last"] < AUTO_SYNC_EVERY:
            return
        _bg["last"] = time.time()

    def run():
        try:
            r = sync()
            if r["published"] or r["held"] or r["updated"]:
                log.warning("Telegram auto-sync: %s", summary(r))
        except Exception as e:  # noqa: BLE001  (a background sync must never take the app down)
            log.warning("Telegram auto-sync failed (%s)", type(e).__name__)

    threading.Thread(target=run, name="telegram-auto-sync", daemon=True).start()


def summary(r):
    return f"{r['published']} published, {r['held']} held as drafts, {r['updated']} updated"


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
            slug = _new_card(now, fields)
        _save(now | {"status": "published", "slug": slug, "auto": False})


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
