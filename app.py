"""TAISP Archives. Run: .venv/bin/streamlit run app.py

Routes: / home · ?page=hall Hackathon Wins (gallery) · ?page=open Open Projects · ?page=teammates[&hack=<slug>]
Find teammates · ?page=invite-inbox · ?e=<slug> exhibit · ?page=submit · ?page=mine your submissions.
"""
import streamlit as st

import admin
import admin_page
import ctf_page
import exhibit_page
import gallery
import invites
import home_page
import inbox_page
import mine_page
import open_page
import ownership
import submit_page
import teammates_page
import telegram_page
import trash_page
import ui

st.set_page_config(page_title=ui.APP_NAME, page_icon="🏛️", layout="wide")

ui.global_style()
ui.page_style()  # shared classes (top bar, cards, icons) for every page
_page = st.query_params.get("page")
_current = "hall" if st.query_params.get("e") else ({"hall": "hall", "teammates": "teammates", "open": "open", "ctf": "ctf"}.get(_page) or (None if _page else "home"))
admin.handle_toggle()  # ?admin=on / off (only when ADMIN_KEY is set)
ui.top_bar(current=_current,
           bell_count=0 if _page == "invite-inbox" else invites.unseen_count(ownership.poster_keys()),
           admin=admin.is_on() if admin.enabled() else None, admin_href=admin.toggle_href() if admin.enabled() else "")
admin.banner()

slug = st.query_params.get("e")
page = st.query_params.get("page")

# Which "page view" this is: the counter goes up when the route changes (pages use it to tell a new visit from a rerun).
_route = (slug, page, st.session_state.get("editing"), st.query_params.get("ask"), st.query_params.get("reply"))
if st.session_state.get("_route") != _route:
    st.session_state._route = _route
    st.session_state._route_n = st.session_state.get("_route_n", 0) + 1
    st.session_state._route_changed = True

if slug:
    exhibit_page.show(slug)
elif page == "submit":
    submit_page.show()
elif page == "mine":
    mine_page.show()
elif page == "hall":
    gallery.show()
elif page == "open":
    open_page.show()
elif page == "ctf":
    ctf_page.show()
elif page == "teammates":
    teammates_page.show()
elif page == "invite-inbox":
    inbox_page.show()
elif page == "admin":  # not linked anywhere; needs ADMIN_KEY in .env
    admin_page.show()
elif page == "telegram":  # admin mode only
    telegram_page.show()
elif page == "trash":  # admin mode only
    trash_page.show()
else:
    home_page.show()

ownership.sync()  # keep the owner-keys cookie up to date
admin.sync()  # admin-mode session cookie

SCROLL_TOP_JS = """<script>
  const go = () => {
    try {
      parent.scrollTo(0, 0);
      parent.document.querySelectorAll('[data-testid="stMain"], [data-testid="stAppViewContainer"]').forEach((e) => e.scrollTop = 0);
    } catch (e) {}
  };
  // The exhibit frame grows as it loads, so check again for a moment, but stop as soon as the user
  // scrolls themselves (wheel, touch, keys, scrollbar drag), so we never yank the page back up.
  const timers = [0, 100, 300, 700, 1200, 2000].map((ms) => setTimeout(go, ms));
  const EVENTS = ["wheel", "touchmove", "keydown", "mousedown"];
  const docs = () => {
    const out = [];
    try {
      out.push(parent.document);
      parent.document.querySelectorAll("iframe").forEach((f) => { try { if (f.contentDocument) out.push(f.contentDocument); } catch (e) {} });
    } catch (e) {}
    return out;
  };
  const watched = [];
  const stop = () => {
    timers.forEach(clearTimeout);
    watched.forEach((d) => EVENTS.forEach((ev) => d.removeEventListener(ev, stop, true)));
  };
  const watch = () => docs().forEach((d) => {
    if (watched.includes(d)) return;
    watched.push(d);
    EVENTS.forEach((ev) => d.addEventListener(ev, stop, { capture: true, passive: true }));
  });
  [0, 300, 1000].forEach((ms) => timers.push(setTimeout(watch, ms)));  // frames appear as the page loads
  setTimeout(stop, 2100);
</script>"""

# Streamlit keeps the scroll position between "pages". When the page changes (opening an exhibit,
# publishing, finishing an edit), jump back to the top. Same-page reruns (e.g. posting a comment) don't.
if st.session_state.pop("_route_changed", False):
    # The counter makes the HTML differ each time, so Streamlit reloads the frame and the script runs again.
    st.iframe(f"<!-- route {st.session_state._route_n} -->" + SCROLL_TOP_JS, height=1)
