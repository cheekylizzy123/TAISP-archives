"""Shared look for the new pages (home, Find teammates, inbox): Mix 4 palette, icons, top bar.

st.html renders straight into the page (no iframe): <style> applies, <a href> links navigate the
whole app, but <svg> and target= are stripped. So icons are stroke SVGs used as CSS masks: they take
the colour of whatever section they sit in.
"""
import base64
from html import escape
from pathlib import Path
from urllib.parse import quote

import streamlit as st

# "TAISP Sticker" palette (see CLAUDE.md "Look"). Meanings: maroon/orange = opportunities,
# peach = teammates/invites, purple = projects. Never white text on peach or orange.
PAGE, CARD, BORDER, INK, MUTED = "#f6f3fb", "#ffffff", "#e4def2", "#1d1535", "#575070"
PURPLE, MAROON, ORANGE, PEACH, LAVENDER = "#3a2d8f", "#8c1d40", "#e8743b", "#f7d9b8", "#e4def2"
PEACH_TEXT = "#8a3f12"  # teammates accent text on white (7:1)
CODE_BG = "#1d1535"
SHADOW = f"3px 3px 0 {INK}"
# older names used by some pages
TEAL, RUST, AMBER, AMBER_TEXT, CHIP_BG, CHIP_TEXT = PURPLE, MAROON, PEACH, PEACH_TEXT, PEACH, INK

_SVG = {
    "people": '<circle cx="9" cy="8" r="3"/><path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6"/><circle cx="17" cy="9" r="2.5"/><path d="M15.5 14.3A5 5 0 0 1 21 19"/>',
    "bubble": '<path d="M4 5h16v11H9l-5 4z"/>',
    "question": '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6v.6"/><path d="M12 17h.01"/>',
    "bell": '<path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4z"/><path d="M10 20a2 2 0 0 0 4 0"/>',
    "pulse": '<path d="M3 12h4l3-7 4 14 3-7h4"/>',
    "flag": '<path d="M5 21V4"/><path d="M5 4h11l-2 4 2 4H5"/>',
    "box": '<path d="M3 7l9-4 9 4-9 4z"/><path d="M3 7v10l9 4 9-4V7"/><path d="M12 11v10"/>',
    "code": '<path d="M8 8l-4 4 4 4"/><path d="M16 8l4 4-4 4"/><path d="M13.5 5l-3 14"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "arrow": '<path d="M5 12h14"/><path d="M13 6l6 6-6 6"/>',
}


def _mask(name):
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="black" '
           f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{_SVG[name]}</svg>')
    url = f'url("data:image/svg+xml,{quote(svg)}")'
    return f".i-{name} {{ -webkit-mask: {url} center/contain no-repeat; mask: {url} center/contain no-repeat; }}"


BASE_CSS = f"""
<style>
  .hb, .hb * {{ box-sizing: border-box; }}
  .hb {{ color: {INK}; font-family: "Inter", system-ui, sans-serif; }}
  .hb a {{ color: inherit; text-decoration: none; }}
  .ico {{ display: inline-block; width: 18px; height: 18px; background: currentColor; flex: none; vertical-align: -3px; }}
  {''.join(_mask(n) for n in _SVG)}
  /* top bar */
  .hb-top {{ background: {PURPLE}; color: #fff; border-radius: 16px; border: 2px solid {INK}; box-shadow: {SHADOW}; padding: 12px 18px; display: flex; align-items: center; gap: 14px; }}
  .hb-top .name {{ font-family: "Archivo Black", system-ui, sans-serif; font-weight: 400; font-size: 21px; }}
  .hb-top {{ flex-wrap: wrap; row-gap: 10px; }}
  .hb-top .brand {{ display: flex; align-items: center; gap: 10px; }}
  .hb-top .logo {{ height: 32px; width: auto; display: block; }}
  .logo-text {{ display: inline-grid; place-items: center; height: 32px; padding: 0 10px; border-radius: 10px; background: #fff; color: {INK};
               border: 2px solid {INK}; font-family: "Archivo Black", system-ui, sans-serif; font-size: 15px; letter-spacing: .04em; }}
  .hb-top .navs {{ display: flex; gap: 4px; flex-wrap: wrap; }}
  .hb-top .nav {{ font-size: 14px; font-weight: 600; padding: 6px 12px; border-radius: 99px; opacity: .92; }}
  .hb-top .nav:hover {{ background: rgba(255,255,255,.14); opacity: 1; }}
  .hb-top .nav.on {{ background: #fff; color: {INK}; opacity: 1; }}
  .hb-top .keycap {{ background: {PEACH}; color: {INK} !important; font-weight: 700; font-size: 14px; padding: 7px 14px; border-radius: 12px;
                     border: 2px solid {INK}; box-shadow: 0 4px 0 {INK}; transition: transform .06s, box-shadow .06s; }}
  .hb-top .keycap:active {{ transform: translateY(3px); box-shadow: 0 1px 0 {INK}; }}
  .hb-top .right {{ margin-left: auto; display: flex; align-items: center; gap: 14px; }}
  .hb-top .acct {{ font-size: 14px; opacity: .95; }}
  .hb-top .avatar {{ width: 36px; height: 36px; border-radius: 50%; background: {PURPLE}; border: 2px solid #fff; display: grid; place-items: center;
                     font-family: "JetBrains Mono", monospace; font-size: 13px; font-weight: 600; }}
  .hb-top .bell {{ position: relative; display: inline-flex; padding: 4px; color: #fff; }}
  .hb-top .bell .ico {{ width: 22px; height: 22px; }}
  .hb-top .bell .n {{ position: absolute; top: -4px; right: -6px; min-width: 18px; height: 18px; border-radius: 9px; background: {ORANGE}; color: {INK};
                      font-size: 11px; font-weight: 700; display: grid; place-items: center; padding: 0 4px; }}
  /* cards and bands */
  .hb-card {{ background: {CARD}; border: 2px solid {INK}; border-radius: 16px; overflow: hidden; box-shadow: {SHADOW}; }}
  .band-rust {{ border-top: 8px solid {MAROON}; }}
  .band-amber {{ border-top: 8px solid {PEACH}; }}
  .band-teal {{ border-top: 8px solid {PURPLE}; }}
  .hb h2, .hb h3 {{ font-family: "Archivo Black", system-ui, sans-serif; font-weight: 400; margin: 0; color: {INK}; }}
  .chip {{ display: inline-block; font-family: "JetBrains Mono", monospace; font-size: 11px; padding: 3px 8px; border-radius: 99px; }}
  .chip-deadline {{ background: {CHIP_BG}; color: {CHIP_TEXT}; }}
  .chip-sample {{ background: #ece6da; color: {MUTED}; }}
  .muted {{ color: {MUTED}; }}
  .adm {{ font-family: "JetBrains Mono", monospace; font-size: 11px; font-weight: 600; color: #fff !important; border: 1px solid rgba(255,255,255,.6);
          border-radius: 99px; padding: 3px 9px; text-decoration: none; margin-left: 4px; opacity: .85; }}
  .adm:hover {{ opacity: 1; }}
  .adm.on {{ background: {MAROON}; border-color: #fff; opacity: 1; }}
  .admin-banner {{ display: flex; gap: 14px; align-items: center; flex-wrap: wrap; background: #f5dde5; border: 2px solid {MAROON};
                   border-radius: 12px; padding: 8px 14px; font-size: 14px; color: {INK}; margin: 0 0 6px; }}
  .admin-banner b {{ color: {MAROON}; font-family: "JetBrains Mono", monospace; text-transform: uppercase; letter-spacing: .05em; font-size: 12px; }}
  .admin-banner span {{ flex: 1; min-width: 200px; }}
  .admin-banner a {{ color: {MAROON} !important; font-weight: 700; }}
  .builton {{ display: flex; align-items: center; gap: 8px; font-family: "JetBrains Mono", monospace; font-size: 12px; font-weight: 600;
              letter-spacing: .04em; color: {PURPLE}; text-transform: uppercase; margin: 2px 0 6px; }}
  .builton .ico {{ width: 14px; height: 14px; transform: scaleX(-1); }}
  .bchip {{ text-transform: none; letter-spacing: 0; font-family: Inter, system-ui, sans-serif; font-size: 14px; font-weight: 700; color: {INK} !important;
            background: {LAVENDER}; border: 2px solid {INK}; border-radius: 99px; padding: 3px 12px; box-shadow: 2px 2px 0 {INK}; text-decoration: none; }}
  a.bchip:hover {{ background: #d6cdee; }}
  .bchip.off {{ box-shadow: none; color: {MUTED} !important; border-style: dashed; }}
  .diff {{ display: inline-flex; align-items: center; gap: 5px; font-size: 11.5px; font-weight: 600; color: {INK}; border: 1px solid;
           border-radius: 99px; padding: 2px 9px 2px 7px; line-height: 1.3; }}
  .diff img {{ display: block; }}
  .btn-amber {{ display: inline-block; background: {PEACH}; color: {INK} !important; font-weight: 700; font-size: 14px; padding: 8px 14px;
                 border-radius: 12px; border: 2px solid {INK}; box-shadow: 0 4px 0 {INK}; transition: transform .06s, box-shadow .06s; }}
  .btn-amber:hover {{ filter: brightness(.97); }}
  .btn-amber:active {{ transform: translateY(3px); box-shadow: 0 1px 0 {INK}; }}
</style>
"""


GLOBAL_CSS = f"""<style>
  /* TAISP Sticker theme for Streamlit's own widgets (every page). */
  .stApp {{ background: {PAGE}; }}
  h1, h2, h3, [data-testid="stHeading"] h1, [data-testid="stHeading"] h2, [data-testid="stHeading"] h3 {{
    font-family: "Archivo Black", system-ui, sans-serif !important; font-weight: 400 !important; color: {INK}; letter-spacing: -.01em; }}
  /* bordered containers = sticker cards */
  [data-testid="stVerticalBlock"][data-test-scroll-behavior] {{
    border: 2px solid {INK} !important; border-radius: 16px !important; box-shadow: {SHADOW}; background: {CARD}; }}
  [data-testid="stExpander"] details {{ border: 2px solid {INK} !important; border-radius: 14px !important; background: {CARD}; }}
  /* buttons: outlined; primary = purple keycap */
  [data-testid^="stBaseButton-secondary"], [data-testid="stBaseButton-secondaryFormSubmit"], [data-testid="stPopoverButton"] {{
    border: 2px solid {INK} !important; border-radius: 14px !important; box-shadow: {SHADOW}; color: {INK} !important; background: {CARD} !important;
    transition: transform .06s, box-shadow .06s; }}
  [data-testid^="stBaseButton-secondary"]:active {{ transform: translate(2px, 2px); box-shadow: 1px 1px 0 {INK}; }}
  [data-testid^="stBaseButton-primary"] {{
    border: 2px solid {INK} !important; border-radius: 14px !important; background: {PURPLE} !important; color: #fff !important;
    box-shadow: 0 4px 0 {INK}; font-weight: 700; transition: transform .06s, box-shadow .06s; }}
  [data-testid^="stBaseButton-primary"]:hover {{ filter: brightness(1.08); }}
  [data-testid^="stBaseButton-primary"]:active {{ transform: translateY(3px); box-shadow: 0 1px 0 {INK}; }}
  [data-testid="stBaseButton-tertiary"] {{ color: {PURPLE} !important; }}
  [data-testid="stLinkButton"] a {{ border: 2px solid {INK} !important; border-radius: 14px !important; box-shadow: {SHADOW}; color: {INK} !important; }}
  /* inputs */
  [data-testid="stTextInputRootElement"], [data-testid="stTextArea"] textarea, [data-testid="stNumberInputContainer"],
  [data-baseweb="select"] > div {{ border: 2px solid {INK} !important; border-radius: 12px !important; }}
  a {{ color: {PURPLE}; }}
  /* checkboxes: 22px box, 2px ink border, white; checked = purple with a white tick; focus ring; 44px rows */
  [data-testid="stCheckbox"] label {{ min-height: 44px; align-items: center !important; cursor: pointer; gap: 10px; }}
  [data-testid="stCheckbox"] label > div:first-of-type {{
    width: 22px !important; height: 22px !important; min-width: 22px; border: 2px solid {INK} !important; border-radius: 6px !important;
    background: #fff !important; box-shadow: 2px 2px 0 {INK}; margin: 0 !important; }}
  [data-testid="stCheckbox"] label:has(input:checked) > div:first-of-type {{
    background: {PURPLE} url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Cpath d='M5 12.5l4.5 4.5L19 7.5' fill='none' stroke='white' stroke-width='3.4' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") center / 18px no-repeat !important; }}
  [data-testid="stCheckbox"] label > div:first-of-type > * {{ display: none; }}  /* our tick replaces Streamlit's */
  [data-testid="stCheckbox"] label:has(input:focus-visible) > div:first-of-type {{ outline: 3px solid {ORANGE}; outline-offset: 2px; }}
  [data-testid="stCheckbox"] label:hover > div:first-of-type {{ border-color: {PURPLE} !important; }}
  /* Submit: project type as big checkbox-style options (one row each; same box + tick as the checkboxes) */
  .stApp [data-testid="stVerticalBlock"].st-key-ptype {{ border: 0 !important; box-shadow: none !important; background: transparent !important; }}
  .st-key-ptype [role="radiogroup"] {{ display: grid !important; gap: 10px; width: 100%; max-width: 760px; }}
  .st-key-ptype [role="radiogroup"] > div {{ position: relative; background: #fff; border: 2px solid {INK}; border-radius: 14px;
    box-shadow: 3px 3px 0 {INK}; padding: 12px 16px 12px 54px; min-height: 64px; }}
  .st-key-ptype [role="radiogroup"] > div:hover {{ border-color: {PURPLE}; }}
  .st-key-ptype [role="radiogroup"] > div:has(input:checked) {{ background: #f1edf9; border-color: {PURPLE}; box-shadow: 3px 3px 0 {PURPLE}; }}
  .st-key-ptype [role="radiogroup"] > div:has(input:focus-visible) {{ outline: 3px solid {ORANGE}; outline-offset: 2px; }}
  .st-key-ptype [data-testid="stRadioOption"] {{ position: static !important; cursor: pointer; margin: 0 !important; }}
  .st-key-ptype [data-testid="stRadioOption"]::after {{ content: ""; position: absolute; inset: 0; border-radius: 12px; }}  /* whole card clickable */
  .st-key-ptype [data-testid="stRadioOption"] p {{ font-weight: 700; font-size: 17px; color: {INK}; }}
  .st-key-ptype [data-testid="stRadioOption"] > div > div:first-child {{ position: absolute; left: 16px; top: 50%; transform: translateY(-50%);
    width: 24px !important; height: 24px !important; border: 2px solid {INK} !important; border-radius: 6px !important; background: #fff !important;
    box-shadow: 2px 2px 0 {INK}; margin: 0 !important; }}
  .st-key-ptype [data-testid="stRadioOption"] > div > div:first-child > * {{ display: none; }}
  .st-key-ptype [data-testid="stRadioOption"]:has(input:checked) > div > div:first-child {{
    background: {PURPLE} url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Cpath d='M5 12.5l4.5 4.5L19 7.5' fill='none' stroke='white' stroke-width='3.4' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") center / 19px no-repeat !important; }}
  .st-key-ptype [role="radiogroup"] > div [data-testid="stCaptionContainer"], .st-key-ptype [role="radiogroup"] > div > div:last-child {{ color: {MUTED}; font-size: 14px; }}
</style>"""


def global_style():
    """Sticker theme for Streamlit widgets. Called once per page from app.py."""
    st.html(GLOBAL_CSS)


def icon(name):
    return f'<span class="ico i-{name}" aria-hidden="true"></span>'


def esc(text):
    return escape(str(text or ""), quote=True)


def page_style():
    """Mix 4 page background + shared classes. Call once at the top of a new-style page."""
    st.html(BASE_CSS)


APP_NAME = "TAISP Archives"   # the one place the platform name is set (page title, top bar)
ASSETS = Path(__file__).resolve().parent / "assets"
NAV = [("Home", "./", "home"), ("Find teammates", "?page=teammates", "teammates"),
       ("Hackathon Wins", "?page=hall", "hall"), ("Open Projects", "?page=open", "open"),
       ("CTF Writeups", "?page=ctf", "ctf")]


def logo_html(cls="logo"):
    """The official TAISP logo from assets/ (taisp_logo.svg or .png), never redrawn; a text placeholder until it's added."""
    for name, mime in (("taisp_logo.svg", "image/svg+xml"), ("taisp_logo.png", "image/png")):
        f = ASSETS / name
        if f.is_file():
            return f'<img class="{cls}" src="data:{mime};base64,{base64.b64encode(f.read_bytes()).decode()}" alt="TAISP">'
    return f'<span class="{cls} logo-text" aria-label="TAISP">TAISP</span>'


def top_bar(current=None, bell_count=0, show_logo=False, admin=None, admin_href=""):
    """Every page, identical (Home included): the name "TAISP Archives" (top left, no logo), nav, Submit a build
    keycap, bell, account label + initials avatar, and (only when ADMIN_KEY is set: admin is True/False) a small
    Admin toggle at the far right."""
    toggle = "" if admin is None else (
        f'<a class="adm{" on" if admin else ""}" href="{esc(admin_href)}" title="{"Turn admin mode off" if admin else "Admin mode (needs the admin key)"}">'
        f'{"Admin: on" if admin else "Admin"}</a>')
    badge = f'<span class="n">{bell_count}</span>' if bell_count else ""
    nav = "".join(f'<a class="nav{" on" if key == current else ""}" href="{href}">{esc(label)}</a>' for label, href, key in NAV)
    st.html(f"""<div class="hb"><div class="hb-top">
      <a class="brand" href="./">{logo_html() if show_logo else ""}<span class="name">{esc(APP_NAME)}</span></a>
      <nav class="navs">{nav}</nav>
      <div class="right">
        <a class="keycap" href="?page=submit">Submit a build</a>
        <a class="bell" href="?page=invite-inbox" title="People interested in your invites">{icon("bell")}{badge}</a>
        <span class="avatar" title="Your account">HZ</span>
        {toggle}
      </div></div></div>""")


def built_on_line(built_on):
    """'Built on <Project>' as a chip linking to that project's exhibit (no link if it was deleted). Nothing if
    there's no parent. Same look as the line at the top of the exhibit page."""
    b = built_on or {}
    if not (b.get("title") or b.get("deleted")):
        return
    if b.get("slug") and not b.get("deleted"):
        chip = f'<a class="bchip" href="?e={esc(b["slug"])}">{esc(b["title"])}</a>'
    else:
        chip = '<span class="bchip off">(deleted project)</span>' if b.get("deleted") else f'<span class="bchip off">{esc(b["title"])}</span>'
    st.html(f"""<div class="hb builton">{icon("arrow")}<span>Built on</span>{chip}</div>""")
