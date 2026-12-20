"""Home page (/): opportunity feed (left); Your activity with the robot, then three doors (right)."""
from datetime import datetime, timedelta

import streamlit as st

import admin
import invites
import opportunities
import ownership
import robot
import telegram_feed
import trash
import ui
from exhibits import all_comment_times
from ui import esc, icon


def activity():
    """Real counts for this browser: unseen interest in your invites, and comments (+ replies) on your exhibits
    in the last 7 days."""
    week_ago = (datetime.now() - timedelta(days=7)).isoformat(timespec="minutes")
    comments = sum(1 for ex in ownership.my_exhibits() for t in all_comment_times(ex) if t >= week_ago)
    return {"interest": invites.unseen_count(ownership.poster_keys()), "comments": comments}


# ---------------------------------------------------------------- Your activity + robot (one self-contained frame,
# so clicking the robot never reruns the page)

def _activity_html(a):
    def row(ic, n, text, href):
        inner = f'{icon(ic)}<span class="t">{esc(text)}</span><span class="badge">{n}</span>'
        return f'<a class="arow" href="{esc(href)}" data-go="{esc(href)}">{inner}</a>' if n else f'<div class="arow off">{inner}</div>'

    return f"""<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Archivo+Black&family=Inter:wght@400;600;700&family=JetBrains+Mono:wght@600&display=swap" rel="stylesheet">
{ui.BASE_CSS}
<style>
  * {{ box-sizing: border-box; }}
  html, body {{ margin: 0; background: transparent; font-family: Inter, system-ui, sans-serif; color: {ui.INK}; }}
  .act {{ margin: 2px 6px 8px 2px; background: #fff; border: 2px solid {ui.INK}; border-top: 8px solid {ui.PURPLE}; border-radius: 16px;
          box-shadow: 3px 3px 0 {ui.INK}; padding: 12px 0 10px; }}
  .head {{ display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; padding: 0 12px 4px 18px; }}
  h2 {{ font-family: "Archivo Black", system-ui, sans-serif; font-weight: 400; font-size: 20px; margin: 6px 0 0; display: flex; gap: 8px; align-items: center; }}
  h2 .ico {{ color: {ui.PURPLE}; width: 20px; height: 20px; }}
  .arow {{ display: flex; align-items: center; gap: 10px; padding: 9px 18px; font-size: 15px; font-weight: 600; color: {ui.INK}; text-decoration: none; }}
  a.arow:hover {{ background: {ui.PAGE}; }}
  .arow .ico {{ color: {ui.PURPLE}; }}
  .arow .t {{ flex: 1; }}
  .badge {{ min-width: 28px; text-align: center; border-radius: 99px; padding: 2px 8px; font-weight: 700; font-size: 12px;
           background: {ui.PURPLE}; color: #fff; border: 2px solid {ui.INK}; }}
  .arow.off {{ opacity: .45; }}
  .arow.off .badge {{ background: {ui.LAVENDER}; color: {ui.MUTED}; }}
  {robot.CSS}
  .bot {{ gap: 3px; }}
  .pill {{ font-size: 8.5px; padding: 2px 7px; box-shadow: 1px 1px 0 {ui.INK}; max-width: 120px; white-space: normal; text-align: center; }}
</style></head><body>
<section class="act">
  <div class="head"><h2>{icon("pulse")} Your activity</h2>{robot.robot_block(80, hint=False)}</div>
  {row("people", a["interest"], "Invites", "?page=invite-inbox")}
  {row("bubble", a["comments"], "Comments", "?page=mine")}
</section>
<script>
  // The frame's sandbox blocks target=_top links, but a function created in the parent page may navigate it.
  document.querySelectorAll("[data-go]").forEach((el) => el.addEventListener("click", (e) => {{
    e.preventDefault();
    try {{ parent.Function("u", "window.location.assign(u)")(new URL(el.dataset.go, parent.document.baseURI).href); }}
    catch (err) {{ window.open(el.dataset.go, "_blank"); }}
  }}));
  {robot.JS}
</script></body></html>"""


# ---------------------------------------------------------------- feed + doors

def _card_html(o):
    return _feed_cards([o])[0]


def _feed_cards(opps):
    cards = []
    for o in opps:
        n = invites.open_count(o["slug"])
        tg = o.get("telegram_post_url") or ""
        tg_link = f'<a class="tg" href="{esc(tg)}" rel="noopener">Open in Telegram ↗</a>' if tg.startswith("https://") else ""
        day, mon = opportunities.closes_parts(o)
        cards.append(f"""
        <article class="opp">
          <div class="date" aria-label="Closes {esc(day)} {esc(mon)}"><span>CLOSES</span><b>{esc(day)}</b><span>{esc(mon)}</span></div>
          <div class="body">
            <div class="opp-top"><span class="kind">{esc(opportunities.kind(o))}</span>
              {opportunities.difficulty_badge(o)}
              <span class="muted when">posted {esc(opportunities.ago(o.get("posted")))}</span></div>
            <div class="trow"><h3>{esc(o.get("title"))}</h3>{"".join(f'<span class="trk">{esc(x)}</span>' for x in opportunities.tracks(o))}</div>
            <p class="details">{esc(o.get("details"))}</p>
            <div class="opp-foot">
              <span class="invites">{icon("people")} {n} open invite{"s" if n != 1 else ""}</span>
              {tg_link}
              <a class="btn-amber" href="?page=teammates&hack={esc(o['slug'])}">Find teammates →</a>
            </div>
          </div>
        </article>""")
    return cards


def _feed_html(opps):
    cards = _feed_cards(opps)
    empty = '<p class="muted" style="padding:16px 18px">No open opportunities right now.</p>'
    return f"""<div class="hb"><section class="hb-card band-rust feed" id="feed">
      <h2 class="sec">{icon("flag")} Opportunity feed</h2>
      {''.join(cards) or empty}
    </section></div>"""


def _doors_html():
    def door(cls, ic, title, text, href, extra=""):
        return f"""<a class="door {cls}" href="{href}">
          <div class="dh">{icon(ic)}<h3>{esc(title)}</h3>{extra}</div>
          <p>{esc(text)} <span class="go">{icon("arrow")}</span></p></a>"""

    return f"""<div class="hb side">
      {door("d-peach", "people", "Open Invites", "Scholars looking for teammates, by hackathon and skill", "?page=teammates")}
      {door("d-purple", "code", "Hackathon Wins", "Finished builds with code walkthroughs, from first version to last", "?page=hall")}
      {door("d-white", "box", "Open Projects", "Still being built. Follow along or ask to join", "?page=open",
            '<span class="chip chip-sample soon">Coming soon</span>')}
    </div>"""


CSS = f"""<style>
  .hb .sec {{ font-size: 20px; display: flex; align-items: center; gap: 8px; padding: 14px 18px 6px; }}
  .hb .feed .sec .ico {{ color: {ui.MAROON}; width: 20px; height: 20px; }}
  .hb .opp {{ border-top: 2px solid {ui.LAVENDER}; padding: 14px 18px; display: flex; gap: 14px; align-items: flex-start; }}
  .hb .opp:first-of-type {{ border-top: 0; }}
  .hb .date {{ flex: none; width: 62px; text-align: center; background: {ui.ORANGE}; color: {ui.INK}; border: 2px solid {ui.INK};
               border-radius: 12px; box-shadow: 2px 2px 0 {ui.INK}; padding: 6px 0; line-height: 1.05;
               font-family: "JetBrains Mono", monospace; font-size: 10px; font-weight: 600; }}
  .hb .date b {{ display: block; font-family: "Archivo Black", system-ui, sans-serif; font-weight: 400; font-size: 24px; margin: 2px 0; }}
  .hb .body {{ flex: 1; min-width: 0; }}
  .hb .opp-top {{ display: flex; gap: 10px; align-items: center; flex-wrap: wrap; font-size: 12px; }}
  .hb .kind {{ font-family: "JetBrains Mono", monospace; font-weight: 600; letter-spacing: .06em; color: {ui.MAROON}; text-transform: uppercase; }}
  .hb .opp h3 {{ font-size: 18px; margin: 0; }}
  .hb .trow {{ display: flex; align-items: center; gap: 4px 6px; flex-wrap: wrap; margin: 6px 0 2px; }}
  .hb .trow h3 {{ margin-right: 4px; }}
  .hb .trk {{ font-family: "JetBrains Mono", monospace; font-size: 11px; font-weight: 600; color: {ui.INK}; background: {ui.LAVENDER};
              border: 1px solid {ui.INK}; border-radius: 99px; padding: 1px 8px; white-space: nowrap; }}
  .hb .details {{ margin: 0 0 10px; color: {ui.MUTED}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .hb .opp-foot {{ display: flex; gap: 12px; align-items: center; flex-wrap: wrap; }}
  .hb .invites {{ color: {ui.PEACH_TEXT}; font-size: 13px; font-weight: 700; display: inline-flex; gap: 6px; align-items: center; }}
  .hb .invites .ico {{ width: 16px; height: 16px; }}
  .hb .tg {{ font-size: 13px; color: {ui.MAROON}; }}
  .hb .opp-foot .btn-amber {{ margin-left: auto; }}
  .hb.side {{ display: grid; gap: 16px; }}
  /* keycap doors */
  .hb .door {{ display: block; padding: 14px 18px; border: 2px solid {ui.INK}; border-radius: 16px; box-shadow: 0 5px 0 {ui.INK};
               transition: transform .06s, box-shadow .06s; }}
  .hb .door:hover {{ filter: brightness(1.03); }}
  .hb .door:active {{ transform: translateY(4px); box-shadow: 0 1px 0 {ui.INK}; }}
  .hb .door .dh {{ display: flex; align-items: center; gap: 8px; }}
  .hb .door h3 {{ font-size: 18px; color: inherit; }}
  .hb .door p {{ margin: 6px 0 0; font-size: 14px; line-height: 1.45; }}
  .hb .door .go .ico {{ width: 14px; height: 14px; vertical-align: -2px; }}
  .hb .d-peach {{ background: {ui.PEACH}; color: {ui.INK}; }}
  .hb .d-purple {{ background: {ui.PURPLE}; color: #fff; }}
  .hb .d-purple h3 {{ color: #fff; }}
  .hb .d-white {{ background: #fff; color: {ui.INK}; }}
  .hb .d-peach p, .hb .d-white p {{ color: {ui.INK}; }}
  .hb .door .soon {{ margin-left: auto; }}
</style>"""


def show():
    telegram_feed.sync_in_background()  # new channel posts reach the feed by themselves (at most every 10 min)
    st.html(CSS)
    left, right = st.columns([2.2, 1], gap="medium")
    with left:
        opps = opportunities.list_open()
        if admin.is_on():  # one block per card, so each gets its own Delete control
            st.html(f'<div class="hb"><section class="hb-card band-rust feed" id="feed"><h2 class="sec">{icon("flag")} Opportunity feed</h2></section></div>')
            for o in opps:
                st.html(f'<div class="hb"><div class="hb-card" style="padding:0">{_card_html(o)}</div></div>')
                admin.delete_control(f"opp-{o['slug']}", f"“{o.get('title', o['slug'])}”", lambda s=o["slug"]: trash.trash_opportunity(s))
        else:
            st.html(_feed_html(opps))
    with right:
        st.iframe(_activity_html(activity()), height="content")
        st.html(_doors_html())
