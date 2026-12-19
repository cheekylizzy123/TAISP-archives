"""Admin mode only (?page=telegram): "Telegram drafts", the posts that weren't published by themselves (they look like ads,
or were edited after an admin changed the card). Approve puts a post in the feed, Reject hides it."""
from datetime import date

import streamlit as st

import admin
import opportunities
import telegram_feed as tf
from ui import esc


def _post_html(d):
    return (f'<div class="hb"><div class="muted" style="font-size:13px">posted {esc(d["posted_at"][:10])}'
            f'{" · edited " + esc(d["edited_at"][:10]) if d["edited_at"] else ""}{" · sample post" if d.get("sample") else ""} · '
            f'<a href="{esc(d["post_url"])}" target="_blank" rel="noopener">Open in Telegram ↗</a></div>'
            f'<div style="white-space:pre-wrap;overflow-wrap:anywhere;margin-top:8px">{esc(d["text"])}</div></div>')


def _done(message):
    st.session_state.tg_flash = message
    st.rerun()


def _act(fn, message):
    if not admin.is_on():
        st.error("Admin mode is off.")
        return
    try:
        fn()
    except tf.DraftError as e:
        st.session_state.tg_error = str(e)
        st.rerun()
    _done(message)


def _draft(d):
    edited = d["status"] == "edited"
    live = opportunities.get(d["slug"]) if edited else None
    k = f"tg-{tf.key(d)}-{d['edited_at']}"  # a new edit gets fresh fields
    with st.container(border=True):
        if edited:
            st.markdown("**Edited upstream.** This post is already in the feed and was edited in Telegram since. "
                        "The fields show the feed card; nothing changes until you update it.")
        elif not d.get("event"):
            st.markdown("**Looks like an ad**, so it wasn't published. Approve it if it's a real event.")
        elif not d.get("deadline"):
            st.markdown("**No clear deadline** in the post, so it wasn't published. Add one and approve it, or reject it.")
        left, right = st.columns(2, gap="large")
        left.html(_post_html(d))
        with right, st.form(k, border=False):
            have = live or {"title": d["title"], "details": d["details"], "closes": d["deadline"], "url": (d["links"] or [""])[0]}
            title = st.text_input("Title", have["title"], max_chars=80)
            details = st.text_input("One-line details", have["details"], max_chars=160)
            a, b = st.columns(2)
            closes = a.date_input("Deadline", date.fromisoformat(have["closes"]) if have["closes"] else None,
                                  help="Leave empty if there is none: the card then stays for 60 days after the post.")
            url = b.text_input("Link", have["url"], max_chars=300)
            if len(d["links"]) > 1:
                st.caption("Links in the post: " + " · ".join(f"`{x.replace('`', '')}`" for x in d["links"]))
            a, b = st.columns(2)
            kind = a.selectbox("Type", opportunities.KINDS, index=opportunities.KINDS.index(opportunities.kind(live)) if live else None)
            level = opportunities.difficulty(live) if live else None
            difficulty = b.selectbox("Difficulty", opportunities.DIFFICULTIES,
                                     index=opportunities.DIFFICULTIES.index(level) if level else None)
            tracks = st.pills("Tracks (optional)", opportunities.TRACKS, selection_mode="multi",
                              default=opportunities.tracks(live) if live else None)
            a, b = st.columns(2)
            ok = a.form_submit_button("Update the feed card" if edited else "Approve", type="primary", width="stretch")
            no = b.form_submit_button("Keep it as it is" if edited else "Reject", width="stretch")
        if no:
            _act(lambda: tf.dismiss(d), "Kept the feed card as it is." if edited else f"Rejected “{d['title']}”.")
        if ok:
            missing = [n for n, v in [("a title", title.strip()), ("the type", kind), ("the difficulty", difficulty)] if not v]
            errors = ["Add " + ", ".join(missing) + "."] if missing else []
            if url.strip() and not url.strip().lower().startswith(("https://", "http://")):
                errors.append("The link should start with https://.")
            if closes and closes < date.today():
                errors.append("The deadline has passed, so the feed would hide it.")
            if errors:
                right.error(" ".join(errors))
                return
            fields = {"kind": kind, "difficulty": difficulty, "title": title.strip(), "details": details.strip(),
                      "tracks": list(tracks or []), "closes": closes.isoformat() if closes else "", "url": url.strip()}
            _act(lambda: tf.publish(d, fields), f"“{title.strip()}” is {'updated' if edited else 'in the opportunity feed'}.")


def show():
    if not admin.is_on():
        st.info("This page is only for admins.")
        return
    a, b = st.columns([4, 1], vertical_alignment="center")
    a.title("Telegram drafts")
    if b.button("Sync now", type="primary", width="stretch"):
        r = tf.sync()
        if r["error"]:
            st.session_state.tg_error = f"The sync didn't work: {r['error']}."
            st.rerun()
        _done(tf.summary(r) + ".")
    st.caption(("Event posts from the Telegram channel go straight into the opportunity feed. Posts that look like ads, or have no clear deadline, wait here."
                if tf.AUTO_PUBLISH else "New posts from the Telegram channel wait here. Nothing shows in the feed until you approve it.")
               + (" Mock mode: Sync now loads sample posts." if tf.use_mock() else ""))
    flash, error = st.session_state.pop("tg_flash", None), st.session_state.pop("tg_error", None)
    if flash:
        st.success(flash)
    if error:
        st.error(error)
    drafts = tf.queue()
    if not drafts:
        st.info("No drafts waiting.")
    for d in drafts:
        _draft(d)
