"""CTF Writeups (?page=ctf): the list (search + Competition / Category chips) and one writeup (?page=ctf&w=<slug>).

Writeups come from ctf.py (data/ctf/*.json today). The flag is never on the page until the reader clicks
Reveal flag: before that only its prefix (e.g. TISC{) and dots are drawn, so it can't be read from the HTML.
"""
import streamlit as st

import ctf
import ui


def _go(slug=None):
    st.query_params.clear()
    st.query_params["page"] = "ctf"
    if slug:
        st.query_params["w"] = slug


def _badge_text(text):
    """Text that's safe inside a :color-badge[...] (no brackets to close it early)."""
    return str(text).replace("[", "(").replace("]", ")")


def _kicker(w):
    """'TISC 2026 · LEVEL 1' line above a title."""
    parts = [w["competition"]] + ([f"Level {w['level']}"] if w["level"] else [])
    return " · ".join(parts)


def show():
    slug = st.query_params.get("w")
    if slug:
        _writeup(slug)
    else:
        _list()


# ---------- list ----------

def _list():
    writeups = ctf.list_writeups()
    left, right = st.columns([4, 1], vertical_alignment="center")
    left.title("CTF Writeups")
    left.caption("How TAISP scholars solved Capture The Flag challenges, step by step. Flags stay hidden until you reveal them.")
    if ctf.SUBMIT_URL:
        right.link_button("Submit a writeup ↗", ctf.SUBMIT_URL, type="primary", width="stretch")
    else:
        right.button("Submit a writeup (coming soon)", disabled=True, width="stretch",
                     help="Writeups will be submitted with a GitHub form and checked by the team before they appear here.")

    if not writeups:
        st.info("No writeups yet.")
        return

    q = st.text_input("Search titles, challenges, topics, tools and solvers", key="ctf_q")
    comps = sorted({w["competition"] for w in writeups})
    cats = [c for c in ctf.CATEGORIES if any(w["category"] == c for w in writeups)]
    cats += sorted({w["category"] for w in writeups} - set(cats))  # any category outside the usual list
    c1, c2 = st.columns([1, 1])
    pick_comps = c1.pills("Competition", comps, selection_mode="multi", key="ctf_comp")
    pick_cats = c2.pills("Category", cats, selection_mode="multi", key="ctf_cat")
    if q or pick_comps or pick_cats:
        st.button("Clear", type="tertiary", on_click=_clear_filters)

    shown = [w for w in writeups if _matches(w, q, pick_comps, pick_cats)]
    st.caption(f"{len(shown)} of {len(writeups)} writeups")
    if not shown:
        st.info("Nothing matches. Try fewer filters, or Clear.")
        return
    cols = st.columns(3)
    for i, w in enumerate(shown):
        with cols[i % 3]:
            _card(w)


def _clear_filters():
    for k in ("ctf_q", "ctf_comp", "ctf_cat"):
        st.session_state.pop(k, None)


def _haystack(w):
    parts = [w["title"], w["competition"], w["category"], w["summary"], w["challenge"], " ".join(w["topics"]),
             " ".join(w["tools"]), " ".join(w["solvers"])]
    return " ".join(parts).lower()


def _matches(w, q, comps, cats):
    """Text: case-insensitive substring. Within a chip row: any of the picked values. Rows: all must match."""
    if q and q.strip().lower() not in _haystack(w):
        return False
    if comps and w["competition"] not in comps:
        return False
    if cats and w["category"] not in cats:
        return False
    return True


def _card(w):
    with st.container(border=True):
        st.html(f'<div class="hb"><span class="muted" style="font-family:\'JetBrains Mono\',monospace;font-size:12px;'
                f'letter-spacing:.06em;text-transform:uppercase">{ui.esc(_kicker(w))}</span></div>')
        st.subheader(w["title"], anchor=False)
        badges = [f":red-badge[{_badge_text(w['category'])}]"] + [f":gray-badge[{_badge_text(t)}]" for t in w["topics"][:3]]
        if w["sample"]:
            badges.append(":orange-badge[Sample]")
        st.markdown(" ".join(badges))
        if w["summary"]:
            st.write(w["summary"])
        if w["solvers"]:
            st.caption("Solved by " + ", ".join(w["solvers"]))
        st.button("Read writeup →", key=f"ctf_open_{w['slug']}", on_click=_go, args=(w["slug"],), width="stretch")


# ---------- one writeup ----------

def _writeup(slug):
    st.button("← All CTF writeups", type="tertiary", on_click=_go)
    w = ctf.load_writeup(slug)
    if not w:
        st.warning("That writeup doesn't exist (it may have been renamed or removed).")
        return

    sample = '<span class="chip chip-sample" style="margin-left:8px">SAMPLE</span>' if w["sample"] else ""
    line = " · ".join([w["category"]] + w["topics"])
    solvers = f'<p class="muted" style="margin:8px 0 0">Solved by {ui.esc(", ".join(w["solvers"]))}</p>' if w["solvers"] else ""
    st.html(f"""<div class="hb" style="margin:6px 0 10px"><div class="hb-card band-rust" style="padding:22px 26px">
      <span class="muted" style="font-family:'JetBrains Mono',monospace;font-size:12px;letter-spacing:.08em;text-transform:uppercase">{ui.esc(_kicker(w))}</span>{sample}
      <h2 style="margin-top:6px;font-size:34px">{ui.esc(w["title"])}</h2>
      <p style="margin:6px 0 0;font-weight:600">{ui.esc(line)}</p>{solvers}
    </div></div>""")

    if w["challenge"] or w["files"]:
        st.subheader("Challenge", anchor=False)
        if w["challenge"]:
            st.markdown(w["challenge"])
        if w["files"]:
            st.caption("Attached files: " + ", ".join(f"`{f}`" for f in w["files"]))

    if w["steps"]:
        st.subheader("How it was solved", anchor=False)
        for i, step in enumerate(w["steps"], 1):
            st.markdown(f"**{i}. {step['title']}**" if step["title"] else f"**Step {i}**")
            if step["text"]:
                st.markdown(step["text"])
            if step["code"]:
                st.code(step["code"], language=step["lang"] or None)  # Streamlit adds a copy button

    if w["why"]:
        st.subheader("Why it worked", anchor=False)
        st.markdown(w["why"])

    if w["tools"]:
        st.subheader("Tools", anchor=False)
        st.markdown(" ".join(f":violet-badge[{_badge_text(t)}]" for t in w["tools"]))

    if w["flag"]:
        _flag(w)

    links = [(label, url) for label, url in (("Original writeup ↗", w["source_url"]), ("Writeup repo ↗", w["repo_url"])) if url]
    if links:
        cols = st.columns(len(links) + 2)
        for col, (label, url) in zip(cols, links):
            col.link_button(label, url, width="stretch")

    prev, nxt = ctf.neighbours(w)
    if prev or nxt:
        st.divider()
        c1, _, c2 = st.columns([2, 1, 2])
        if prev:
            c1.button(f"← Level {prev['level']}: {prev['title']}" if prev["level"] else f"← {prev['title']}",
                      key="ctf_prev", on_click=_go, args=(prev["slug"],), width="stretch")
        if nxt:
            c2.button(f"Level {nxt['level']}: {nxt['title']} →" if nxt["level"] else f"{nxt['title']} →",
                      key="ctf_next", on_click=_go, args=(nxt["slug"],), width="stretch")


def _toggle_flag(key):
    st.session_state[key] = not st.session_state.get(key, False)


def _flag(w):
    """Hidden by default. Before Reveal only the prefix (e.g. 'TISC{') and dots are sent to the browser."""
    key = f"ctf_reveal_{w['slug']}"
    st.subheader("Flag", anchor=False)
    if st.session_state.get(key):
        st.code(w["flag"], language=None)
        st.button("Hide flag", icon=":material/visibility_off:", key=f"{key}_hide", on_click=_toggle_flag, args=(key,))
        return
    prefix = w["flag"].split("{", 1)[0] + "{" if "{" in w["flag"] else ""
    st.html(f"""<div class="hb"><div style="font-family:'JetBrains Mono',monospace;font-size:16px;background:{ui.CODE_BG};color:#fff;
      border-radius:12px;padding:14px 18px;letter-spacing:.12em">{ui.esc(prefix)}<span style="opacity:.55">●●●●●●●●●●●●●●</span>{"}" if prefix else ""}</div>
      <p class="muted" style="margin:8px 0 0;font-size:14px">Want to try the challenge yourself first? Keep it hidden.</p></div>""")
    st.button("Reveal flag", icon=":material/visibility:", key=f"{key}_show", type="primary", on_click=_toggle_flag, args=(key,))
