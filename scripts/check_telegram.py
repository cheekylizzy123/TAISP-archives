"""Checks the Telegram feed with the sample updates, in a temporary folder (no network, real data untouched).

    .venv/bin/python scripts/check_telegram.py
"""
import contextlib
import copy
import io
import json
import logging
import os
import sys
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import requests  # noqa: E402

import opportunities  # noqa: E402
import telegram_feed as tf  # noqa: E402

os.environ["USE_MOCK"] = "true"
tf.SOURCE = "bot"  # the sample updates are Bot API updates; the web reader is checked further down
tmp = Path(tempfile.mkdtemp())
tf.DATA_DIR, opportunities.OPP_DIR = tmp / "telegram", tmp / "opportunities"
C = tf.MOCK_CHANNEL
SAMPLE = json.loads(tf.MOCK_FILE.read_text(encoding="utf-8"))["result"]
tf.AUTO_PUBLISH = False  # first the queue with every post held, automatic publishing further down
FIELDS = {"kind": "External", "difficulty": "Advanced", "tracks": [], "details": "x", "closes": "2099-01-01", "url": ""}
failed = 0


def check(name, ok):
    global failed
    failed += not ok
    print("ok  " if ok else "FAIL", name)


def feed(*updates):
    """Sync exactly these updates."""
    tf._fetch = lambda: (list(updates), None)
    return tf.sync()


def update(n, base, kind="channel_post", **changes):
    msg = copy.deepcopy(next(iter(v for k, v in base.items() if k != "update_id"))) | changes
    return {"update_id": n, kind: msg}


real_fetch = tf._fetch
r = tf.sync()
one, two = tf._load(C, 101), tf._load(C, 102)
check("sample sync: 3 held, 1 updated", (r["published"], r["held"], r["updated"]) == (0, 3, 1))
check("title = first line", one["title"] == "Harbour Robotics Challenge 2027" and two["title"] == "Data Story Jam")
check("links after emojis, in a text and in a caption",
      one["links"] == ["https://example.com/harbour-robotics"] and two["links"] == ["https://example.com/data-story-jam"])
check("post_url", one["post_url"] == f"https://t.me/{C}/101")
check("the edit updated the pending draft's deadline", one["deadline"] == "2027-01-29" and one["status"] == "pending")
check("no deadline line: the event day", two["deadline"] == "2027-02-06")
check("no author or chat data stored", "Sample Author" not in json.dumps(one) + json.dumps(two) and "chat" not in one)
check("nothing in the public feed before approval", opportunities.list_all() == [])
check("second sync finds nothing (offset)", tf.sync() == {"published": 0, "held": 0, "updated": 0, "error": None})

r = feed(update(6001, SAMPLE[0]))
check("same message_id again: no duplicate", r["held"] == 0 and len(tf.queue()) == 3)
other = {"id": 1, "username": "another_channel", "type": "channel"}
r = feed(update(6002, SAMPLE[0], message_id=900, chat=other), update(6003, SAMPLE[0], message_id=901, chat={"id": 2, "type": "channel"}))
check("posts from other channels ignored", (r["held"], r["updated"]) == (0, 0) and len(tf.queue()) == 3)
r = feed({"update_id": 6004, "channel_post": {"message_id": 133}}, update(6005, SAMPLE[0], message_id=104, date="?"),
         update(6006, SAMPLE[0], message_id=105))
check("an unreadable post doesn't block the next one", r["held"] == 1 and tf._load(C, 105))

tf.publish(one, FIELDS | {"title": "Robotics"})
check("approve publishes it, with the post link", [o["telegram_post_url"] for o in opportunities.list_open()] == [one["post_url"]])
feed(update(6007, SAMPLE[0], "edited_channel_post", text="Changed title", entities=[], edit_date=1797600000))
check("edit after publishing: flagged, feed card unchanged",
      tf._load(C, 101)["status"] == "edited" and opportunities.list_all()[0]["title"] == "Robotics")
tf.dismiss(tf._load(C, 101))
check("keep as it is: leaves the queue, stays in the feed", tf._load(C, 101)["status"] == "published" and len(opportunities.list_all()) == 1)
tf.dismiss(two)
tf.dismiss(tf._load(C, 103))
feed(update(6008, SAMPLE[1], "edited_channel_post", caption="New caption", edit_date=1797600000))
check("rejected stays rejected after an edit", tf._load(C, 102)["status"] == "rejected")
feed(update(6009, SAMPLE[0], "edited_channel_post", message_id=105, text="Fresh text", entities=[], edit_date=1797600000))
try:
    tf.publish({**tf._load(C, 105), "edited_at": ""}, FIELDS | {"title": "Old"})
    check("approving an outdated draft is refused", False)
except tf.DraftError:
    check("approving an outdated draft is refused", True)

tf.add_by_hand(FIELDS | {"title": "By hand", "telegram_post_url": f"https://t.me/s/{C.upper()}/105?single"})
check("pasting a drafted post's link settles the draft", tf._load(C, 105)["status"] == "published" and tf.queue() == [])
try:
    tf.add_by_hand(FIELDS | {"title": "Twice", "telegram_post_url": f"https://t.me/{C}/105"})
    check("pasting it again is refused", False)
except tf.DraftError:
    check("pasting it again is refused", True)
tf.add_by_hand(FIELDS | {"title": "Pasted first", "telegram_post_url": f"https://t.me/{C}/106"})
r = feed(update(6010, SAMPLE[0], message_id=106))
check("a post pasted before the sync gets no draft", r["held"] == 0 and tf.queue() == [])

P = date(2026, 12, 17)
for text, want in [("Deadline: 12 Jan 2027", "2027-01-12"), ("Applications close on January 5th", "2027-01-05"),
                   ("Apply here by 2027-02-01", "2027-02-01"), ("Closes 31/01/2027", "2027-01-31"), ("Closes 05/01/2027", ""),
                   ("Hackathon on 12 Jan 2027", ""), ("Deadline extended from 12 Jan to 19 Jan", ""),
                   ("Deadline: 12 Nov 2026", ""), ("Closes 10-12 Jan", ""), ("Closes soon", ""), ("Deadline 31 Feb 2027", "")]:
    check(f"deadline: {text!r} -> {want or 'empty'}", tf._deadline(text, P) == want)

# Automatic publishing, from an empty folder
tf.AUTO_PUBLISH, tf.DATA_DIR, opportunities.OPP_DIR = True, tmp / "auto", tmp / "auto-opps"
r = feed(*SAMPLE)
cards = {o["title"]: o for o in opportunities.list_all()}
check("auto: 2 events published, the ad held, 1 updated", (r["published"], r["held"], r["updated"]) == (2, 1, 1))
check("auto: the ad is not in the feed, only in the queue", set(cards) == {"Harbour Robotics Challenge 2027", "Data Story Jam"}
      and [d["message_id"] for d in tf.queue()] == [103])
robot = cards["Harbour Robotics Challenge 2027"]
check("auto: the post's edit reached the card", robot["closes"] == "2027-01-29")
check("auto: level, tracks and details come from the post", (robot["difficulty"], robot["tracks"], robot["details"], robot["kind"]) ==
      ("Experienced", ["Hardware/IoT", "AI/ML"], "Build a small robot that sorts recycling.", "External"))
check("auto: without a description, where and who", cards["Data Story Jam"]["details"] == "Singapore · by Sample Organiser")
opportunities.save(robot | {"title": "Changed by an admin"})
feed(update(7001, SAMPLE[3], "edited_channel_post", edit_date=1797600000, text=SAMPLE[0]["channel_post"]["text"]))
check("auto: a card an admin changed is flagged, not overwritten", opportunities.get(robot["slug"])["title"] == "Changed by an admin"
      and tf._load(C, 101)["status"] == "edited")
L = ["https://example.com"]
for text, want in [("Hack Day\n📅 Sat Jan 9 · 📍 NTU", True), ("Hack Day\n📆 When: 9–10 January", True), ("Campus Hackathon on 9 Jan 2027, sign up!", True),
                   ("Hack Day\n📅 Sat Jan 9\nPrizes include a 20% off voucher", True), ("Hack Day #ad\n📅 Sat Jan 9", False),
                   ("Sponsored post\n📅 Sat Jan 9", False), ("Win every hackathon! Our course is 50% off until 9 Jan 2027", False),
                   ("Happy new year everyone", False), ("New phone out 9 Jan 2027", False)]:
    check(f"event or ad: {text!r} -> {'event' if want else 'held'}", tf.is_event(text, L) == want)
check("no link: held", not tf.is_event("Hack Day\n📅 Sat Jan 9", []))
for cal, want in [("📅 submissions Dec 08 - 31, 2026 · 📍 Online", "2026-12-31"), ("📅 submissions Dec 01, 2026 - Jan 25, 2027", "2027-01-25"),
                  ("📅 Jan 6 - Jan 8, 2027", "2027-01-06"), ("📅 Thu Dec 10, 7:00 PM", "2026-12-10"), ("📅 4–5 January 2027", "2027-01-04"),
                  ("📅 Proposal submission: 29 May–12 June", ""), ("📅 Dec 1 - 31, 2026\n⏰ submissions due Dec 20, 2026 @ 11:45pm PST", "2026-12-20")]:
    check(f"dates: {cal!r} -> {want or 'empty'}", tf._template_deadline("T\n" + cal, P) == want)

# The public channel page (SOURCE = "web"), from a saved copy: no network
tf.SOURCE, tf.AUTO_PUBLISH, tf.DATA_DIR, opportunities.OPP_DIR = "web", True, tmp / "web", tmp / "web-opps"
os.environ.update(USE_MOCK="false", TELEGRAM_CHANNEL="@Sample_Web", TELEGRAM_BOT_TOKEN="")
check("web mode needs no token", not tf.use_mock() and tf.channel() == "sample_web")


def post(n, body, when="2026-12-18T08:00:00+00:00"):
    return (f'<div class="tgme_widget_message_wrap"><div class="tgme_widget_message js-widget_message" data-post="Sample_Web/{n}">'
            f'<div class="tgme_widget_message_text js-message_text" dir="auto">{body}</div>'
            f'<div class="tgme_widget_message_footer"><a class="tgme_widget_message_date" href="https://t.me/Sample_Web/{n}">'
            f'<time datetime="{when}" class="time">16:00</time></a></div></div></div>')


EVENT = ('<i class="emoji"><b>🛠</b></i> <b>Web Hack 2027</b><br/><br/><i class="emoji"><b>📅</b></i> submissions Dec 18, 2026 - Jan 20, 2027'
         ' · <i class="emoji"><b>📍</b></i> Online<br/><i class="emoji"><b>🌱</b></i> Beginner friendly<br/>Build something &amp; ship it.'
         '<br/><i class="emoji"><b>🔗</b></i> <a href="https://example.com/web-hack" target="_blank">https://example.com/web-hack</a>'
         ' <a href="https://t.me/someone">@someone</a>')
PAGE = [post(7, EVENT), post(8, "Happy holidays, see you next year!"),
        post(9, EVENT.replace("Web Hack 2027", "Old Hack").replace("Jan 20, 2027", "Dec 1, 2026").replace("Dec 18, 2026", "Nov 1, 2026"), "2026-11-01T08:00:00+00:00")]


class Page:
    def __init__(self, text):
        self.text = text

    def raise_for_status(self):
        pass


real_get = requests.get
requests.get = lambda url, **kw: Page("<html>" + "".join(PAGE) + "</html>")
tf._fetch = real_fetch
r = tf.sync()
web = opportunities.list_all()
check("web: the event is published, the chatter held, the closed one skipped", (r["published"], r["held"], r["updated"]) == (1, 1, 0)
      and [o["title"] for o in web] == ["Web Hack 2027"])
check("web: text, link (not the t.me mention), deadline, level", (web[0]["details"], web[0]["url"], web[0]["closes"], web[0]["difficulty"],
      web[0]["telegram_post_url"]) == ("Build something & ship it.", "https://example.com/web-hack", "2027-01-20", "Beginner-friendly",
                                       "https://t.me/Sample_Web/7"))
PAGE.append(post(10, "<b>Mystery Hack</b><br/>📅 sometime soon<br/><a href=\"https://example.com/m\">link</a>"))
r = tf.sync()
check("web: an event without a clear deadline is published too", r["published"] == 1 and [d["message_id"] for d in tf.queue()] == [8])
tf.SOURCE = "bot"
os.environ["USE_MOCK"] = "true"
started = []
tf.threading.Thread = lambda **kw: type("T", (), {"start": lambda self: started.append(kw["name"])})()
tf.sync_in_background()
check("auto-sync never runs in mock mode", started == [])
os.environ["USE_MOCK"] = "false"
tf.SOURCE = "web"
tf.sync_in_background()
tf.sync_in_background()
check("auto-sync starts once per 10 minutes", started == ["telegram-auto-sync"])
check("web: next sync, same page: nothing", tf.sync() == {"published": 0, "held": 0, "updated": 0, "error": None})
PAGE[0] = post(7, EVENT.replace("Jan 20, 2027", "Jan 27, 2027"))
r = tf.sync()
check("web: changed text = an edit, the card follows", r["updated"] == 1 and {o["title"]: o["closes"] for o in opportunities.list_all()}["Web Hack 2027"] == "2027-01-27")
requests.get = lambda url, **kw: Page("<html>no posts here</html>")
check("web: an empty page is an error", tf.sync()["error"])
requests.get = real_get
tf.SOURCE = "bot"

# Live mode with a fake token: a failed request must not crash, or leak the token.
os.environ.update(USE_MOCK="false", TELEGRAM_BOT_TOKEN="123:FAKE-SECRET", TELEGRAM_CHANNEL="https://t.me/My_Channel")
check("channel name is normalised", tf.channel() == "my_channel")
tf._fetch = real_fetch
logs, sent = io.StringIO(), {}
logging.basicConfig(stream=logs, level=logging.DEBUG, force=True)


def fail(url, **kw):
    sent.update(kw)
    raise requests.ConnectionError(f"failed: {url}")


real_get, requests.get = requests.get, fail
with contextlib.redirect_stdout(logs), contextlib.redirect_stderr(logs):
    updates, result = tf.fetch_updates(), tf.sync()
check("network error: [] and a short log line", updates == [] and result["error"] and "couldn't reach Telegram" in logs.getvalue())
check("the token is never logged", "FAKE-SECRET" not in logs.getvalue() + str(result))
check("10 s timeout, channel posts only", sent["timeout"] == 10 and json.loads(sent["params"]["allowed_updates"]) == ["channel_post", "edited_channel_post"])
tf._save_offset(42)
tf.fetch_updates()
check("the stored offset is sent", sent["params"]["offset"] == 42)
state = json.loads((tf.DATA_DIR / "state.json").read_text())
state["live"]["saved_at"] = datetime(2026, 1, 1, tzinfo=timezone.utc).isoformat()
(tf.DATA_DIR / "state.json").write_text(json.dumps(state))
check("a stale offset is dropped", tf._offset() is None)
requests.get = real_get

print("\nall Telegram checks OK" if not failed else f"\n{failed} checks FAILED")
sys.exit(bool(failed))
