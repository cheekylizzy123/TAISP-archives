"""Admin only, not linked anywhere (?page=admin): "Add to feed", a form that writes data/opportunities/<slug>.json.

Needs admin mode (admin.py: the Admin toggle in the top bar, ADMIN_KEY in .env). Without ADMIN_KEY the page is off.
"""
from datetime import datetime

import streamlit as st

import admin
import opportunities
import telegram_feed


def show():
    st.title("Add to feed")
    if not admin.enabled():
        st.info("The admin page is off. Set ADMIN_KEY in .env to turn it on.")
        return
    if not admin.is_on():
        st.info("Turn on admin mode first: click **Admin** at the top right of the top bar.")
        return

    done = st.session_state.pop("admin_added", None)
    if done:
        st.success(f"Added “{done}” to the opportunity feed.")
    with st.form("add-opp", clear_on_submit=True):
        c1, c2 = st.columns(2)
        kind = c1.selectbox("Type", opportunities.KINDS, index=None)
        difficulty = c2.selectbox("Difficulty", opportunities.DIFFICULTIES, index=None)
        title = st.text_input("Title", max_chars=80)
        picked = st.pills("Tracks (optional)", opportunities.TRACKS, selection_mode="multi", default=None)
        details = st.text_input("One-line details", max_chars=160)
        c1, c2 = st.columns(2)
        closes = c1.date_input("Closes", value=None)
        url = c2.text_input("Link (optional)", max_chars=300)
        tg = st.text_input("Telegram post link (optional)", max_chars=300)
        if st.form_submit_button("Add to feed", type="primary"):
            missing = [n for n, v in [("the type", kind), ("the difficulty", difficulty), ("a title", title.strip()),
                                      ("details", details.strip()), ("the closing date", closes)] if not v]
            bad = [n for n, v in [("link", url), ("Telegram link", tg)] if v.strip() and not v.strip().startswith("https://")]
            if missing or bad:
                st.error(" ".join(filter(None, ["Add " + ", ".join(missing) + "." if missing else "",
                                                 ("The " + " and ".join(bad) + " should start with https://.") if bad else ""])))
                return
            o = {"kind": kind, "difficulty": difficulty, "title": title.strip(), "details": details.strip(),
                 "tracks": list(picked or []), "closes": closes.isoformat(), "posted": datetime.now().isoformat(timespec="minutes"), "url": url.strip(),
                 "source": "manual", "telegram_post_url": tg.strip()}
            try:
                telegram_feed.add_by_hand(o)  # also settles the post's Telegram draft, if there is one
            except telegram_feed.DraftError as e:
                st.error(str(e))
                return
            st.session_state.admin_added = o["title"]
            st.rerun()
