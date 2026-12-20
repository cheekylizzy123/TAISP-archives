"""Admin mode: for cleaning up listings. Off and invisible unless ADMIN_KEY is set in .env.

- The top bar shows a small "Admin" toggle (only when ADMIN_KEY is set). Turning it on asks for the key once
  (constant-time compare). It's remembered for the browser session: the page links reload the app (a new
  Streamlit session), so a session cookie "hall_admin" holds an HMAC of the key (never the key itself).
- Toggling goes through ?admin=on / ?admin=off (handle_toggle, called by app.py before the top bar).
- When on: a banner with links to Add to feed, Telegram drafts, the Trash and "Turn off", and Delete buttons on exhibits, invites,
  opportunities and discussion comments/replies. Every delete asks inline first and moves things to data/trash/
  (trash.py), and every admin action re-checks is_on() in Python.
"""
import hashlib
import hmac
import json
import os

import streamlit as st

import agent  # noqa: F401  (loads .env)
from ui import esc

COOKIE = "hall_admin"


def enabled():
    return bool(os.getenv("ADMIN_KEY", ""))


def _token():
    return hmac.new(os.getenv("ADMIN_KEY", "").encode(), b"taisp-admin-session-v1", hashlib.sha256).hexdigest()


def is_on():
    if not enabled():
        return False
    state = st.session_state.get("admin_on")
    if state is not None:
        return bool(state)
    cookie = st.context.cookies.get(COOKIE, "") if hasattr(st, "context") else ""
    return bool(cookie) and hmac.compare_digest(str(cookie), _token())


def _set_cookie(on):
    st.session_state.admin_cookie = "set" if on else "clear"


def handle_toggle():
    """Before the top bar: ?admin=off turns admin mode off; ?admin=on when it's already on is just tidied away.
    (Asking for the key happens under the top bar, in banner().)"""
    want = st.query_params.get("admin")
    if not want:
        return
    if not enabled() or want not in ("on", "off"):
        st.query_params.pop("admin", None)
    elif want == "off":
        st.session_state.admin_on = False
        _set_cookie(False)
        st.query_params.pop("admin", None)
    elif is_on():
        st.query_params.pop("admin", None)


def _unlock_form():
    with st.container(border=True):
        st.markdown("**Turn on admin mode**")
        with st.form("admin-unlock"):
            key = st.text_input("Admin key (ADMIN_KEY in .env)", type="password")
            a, b, _ = st.columns([1, 1, 4])
            ok = a.form_submit_button("Turn on", type="primary", width="stretch")
            cancel = b.form_submit_button("Cancel", width="stretch")
        if cancel:
            st.query_params.pop("admin", None)
            st.rerun()
        if ok:
            if hmac.compare_digest(key.encode(), os.getenv("ADMIN_KEY", "").encode()):
                st.session_state.admin_on = True
                _set_cookie(True)
                st.query_params.pop("admin", None)
                st.rerun()
            st.error("That key is wrong.")


def toggle_href():
    """The top bar's toggle link: keeps the current page, adds admin=on/off."""
    params = {k: v for k, v in st.query_params.to_dict().items() if k != "admin"}
    params["admin"] = "off" if is_on() else "on"
    from urllib.parse import urlencode
    return "?" + urlencode(params)


def banner():
    """Under the top bar: the key prompt (after clicking Admin), or the Admin mode banner when it's on."""
    if enabled() and st.query_params.get("admin") == "on" and not is_on():
        _unlock_form()
    if not is_on():
        return
    off = toggle_href()
    st.html(f"""<div class="hb admin-banner"><b>Admin mode</b><span>Delete buttons are visible on listings. Deleted things go to the Trash and can be restored.</span>
      <a href="?page=admin">Add to feed</a><a href="?page=telegram">Telegram drafts</a><a href="?page=trash">Trash</a><a href="{esc(off)}">Turn off</a></div>""")
    flash = st.session_state.pop("admin_flash", None)
    if flash:
        st.toast(flash, icon="🗑️")


def sync():
    """Write or clear the session cookie (call once per page, at the end)."""
    what = st.session_state.pop("admin_cookie", None)
    if not what:
        return
    value = _token() if what == "set" else ""
    tail = "; path=/; SameSite=Lax" if what == "set" else "; path=/; max-age=0; SameSite=Lax"
    st.iframe(f"""<script>try {{ parent.Function("c", "document.cookie = c")({json.dumps(COOKIE + "=" + value + tail)}); }} catch (e) {{}}</script>""",
              height=1)


def delete_control(key, title, on_yes, container=None, after=None):
    """A Delete button that asks inline ("Delete <title>? Yes / Cancel") before calling on_yes(). Admin mode only.
    on_yes may raise trash.TrashError (shown as an error). after(): optional, runs after a successful delete."""
    if not is_on():
        return
    import trash
    box = container or st
    ck = f"adm_confirm_{key}"
    if st.session_state.get(ck):
        with box.container(border=True):
            st.markdown(f"**Delete {title}?** It goes to the Trash (restorable).")
            a, b = st.columns(2)
            if a.button("Yes, delete", key=f"adm_yes_{key}", type="primary", width="stretch"):
                st.session_state.pop(ck, None)
                if not is_on():
                    st.error("Admin mode is off.")
                    return
                try:
                    on_yes()
                except trash.TrashError as e:
                    st.error(str(e))
                    return
                st.session_state.admin_flash = f"Deleted {title}. It's in the Trash."
                if after:
                    after()
                st.rerun()
            if b.button("Cancel", key=f"adm_no_{key}", width="stretch"):
                st.session_state.pop(ck, None)
                st.rerun()
    else:
        box.button("🗑 Delete", key=f"adm_del_{key}", width="stretch", help="Admin: move to the Trash",
                   on_click=lambda: st.session_state.update({ck: True}))
