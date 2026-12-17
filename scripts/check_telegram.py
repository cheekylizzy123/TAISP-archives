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
tmp = Path(tempfile.mkdtemp())
tf.DATA_DIR, opportunities.OPP_DIR = tmp / "telegram", tmp / "opportunities"
C = tf.MOCK_CHANNEL
SAMPLE = json.loads(tf.MOCK_FILE.read_text(encoding="utf-8"))["result"]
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
check("sample sync: 2 new drafts, 1 updated", (r["new"], r["updated"]) == (2, 1))
check("title = first line", one["title"] == "🚀 Harbour Robotics Challenge 2027" and two["title"] == "Data Story Jam")
check("links: url after an emoji, text_link in a caption",
      one["links"] == ["https://example.com/harbour-robotics"] and two["links"] == ["https://example.com/data-story-jam"])
check("post_url", one["post_url"] == f"https://t.me/{C}/101")
check("the edit updated the pending draft's deadline", one["deadline"] == "2027-01-29" and one["status"] == "pending")
check("an event date is not taken as the deadline", two["deadline"] == "")
check("no author or chat data stored", "Sample Author" not in json.dumps(one) + json.dumps(two) and "chat" not in one)
check("nothing in the public feed before approval", opportunities.list_all() == [])
check("second sync finds nothing (offset)", tf.sync() == {"new": 0, "updated": 0, "error": None})

r = feed(update(6001, SAMPLE[0]))
check("same message_id again: no duplicate", r["new"] == 0 and len(tf.queue()) == 2)
other = {"id": 1, "username": "another_channel", "type": "channel"}
r = feed(update(6002, SAMPLE[0], message_id=900, chat=other), update(6003, SAMPLE[0], message_id=901, chat={"id": 2, "type": "channel"}))
check("posts from other channels ignored", (r["new"], r["updated"]) == (0, 0) and len(tf.queue()) == 2)
r = feed({"update_id": 6004, "channel_post": {"message_id": 103}}, update(6005, SAMPLE[0], message_id=104, date="?"),
         update(6006, SAMPLE[0], message_id=105))
check("an unreadable post doesn't block the next one", r["new"] == 1 and tf._load(C, 105))

tf.publish(one, FIELDS | {"title": "Robotics"})
check("approve publishes it, with the post link", [o["telegram_post_url"] for o in opportunities.list_open()] == [one["post_url"]])
feed(update(6007, SAMPLE[0], "edited_channel_post", text="Changed title", entities=[], edit_date=1797600000))
check("edit after publishing: flagged, feed card unchanged",
      tf._load(C, 101)["status"] == "edited" and opportunities.list_all()[0]["title"] == "Robotics")
tf.dismiss(tf._load(C, 101))
check("keep as it is: leaves the queue, stays in the feed", tf._load(C, 101)["status"] == "published" and len(opportunities.list_all()) == 1)
tf.dismiss(two)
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
check("a post pasted before the sync gets no draft", r["new"] == 0 and tf.queue() == [])

P = date(2026, 12, 17)
for text, want in [("Deadline: 12 Jan 2027", "2027-01-12"), ("Applications close on January 5th", "2027-01-05"),
                   ("Apply here by 2027-02-01", "2027-02-01"), ("Closes 31/01/2027", "2027-01-31"), ("Closes 05/01/2027", ""),
                   ("Hackathon on 12 Jan 2027", ""), ("Deadline extended from 12 Jan to 19 Jan", ""),
                   ("Deadline: 12 Nov 2026", ""), ("Closes 10-12 Jan", ""), ("Closes soon", ""), ("Deadline 31 Feb 2027", "")]:
    check(f"deadline: {text!r} -> {want or 'empty'}", tf._deadline(text, P) == want)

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
