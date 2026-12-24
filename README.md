# TAISP Archives

**Everything related to hackathons, in one place.** A web app for NTU Turing AI Scholars (TAISP) that turns every student project into an interactive **exhibit** juniors can learn from (see what each project does, how it's built, discuss it, build on it), that comes with an **opportunity feed** and a **Find teammates** board.

Built with Python + Streamlit. No database: everything is JSON files in `data/`. The hackathon demo data has been removed; the opportunity feed holds real events from the EventSonar Telegram channel.

---

## What's in it:

### Home 
- **Opportunity feed**: hackathons and TAISP events, soonest deadline first (closed ones hidden). Each card has a date block, type (External / TAISP Event), a **difficulty level** (Beginner-friendly / Experienced / Advanced), **track tags**, the number of open invites and the option to form teams of your own through **Find teammates →**.
- **Your activity** with the TAISP **robot mascot** (click it to change its mood), counts of new interest in your invites and new comments on your exhibits.
- Buttons to **Open Invites**, **Hackathon Wins** and **Open Projects** (WIP).

### Find teammates 
- Open invites with name, year and major, the hackathon they're joining, **I bring / Looking for** skill tags, and spots open. Filtered by skill or difficulty.
- **Post an open invite**: opportunity, name, major (CS / DSAI / AISC), year (Y1 to Y4), skill tags, spots.
- **I'm interested**: name, Telegram username, optional message. Only the poster ever sees the username, in their **inbox** (the bell in the top bar).

### Hackathon Wins 
- Every finished project as a card: search, filter by year and track (AI/ML, Data, Cybersecurity, Hardware/IoT, Web/App, Education, Sustainability, Health).

### Exhibit page 
- **"Built on <Project>"** at the top when it builds on another project; a **Version** dropdown when it has several versions.
- **Placard**: the problem statement, how the project works (plus self-reported key results), tech stack, learning pointers, unfinished business, demo video.
- **User mode, "what it does"**: the screenshot with a spotlight on each part, step by step.
- **Builder mode, "how it's built"**: a large screenshot with clickable pins; beside it the **whole source file** jumping to that pin's lines, **WHY cards** in the code where the builders explain their decisions, and an **AI chat** that explains the selected code in plain English and answers follow-up questions. **Enlarge** (⤢) opens code + chat in a big overlay.
- Hardware projects show a photo, a wiring diagram and part cards; backend projects show an architecture diagram instead of a screenshot.
- **Project map**: the project it was built on and the projects built on it.
- **Discussion** per pin plus a general thread, tagged **Feedback** or **Question**, with replies.
- **Build on this**: opens the project's GitHub repo.

### Submit a build 
1. Pick the type: **App**, **Hardware** or **Backend (no UI)**.
2. Paste a public GitHub repo, add a screenshot (or a photo / wiring diagram), tick "I own or wrote this".
3. The **repo agent** (Claude) reads the code through the GitHub API, while the robot works beside the live log. It drafts the placard, places 3–4 pins on real code, and flags decision lines as **WHY** questions. It never runs any code from the repo.
4. **Review**: drag pins into place, edit everything, and answer every WHY (the orange **Explain your decisions** panel; the publish button tells you how many are left).
5. **Publish**. That browser can edit the exhibit later (**Your submissions**).

Private or broken repo links are stopped before the agent runs (with a "make it public, then Check again" message and a README-upload fallback). A run is capped at 2 minutes.

### CTF Writeups
`?page=ctf`: how TAISP scholars solved Capture The Flag challenges. Search, filter by competition and category, and open a writeup to see the challenge, the steps (code blocks with a copy button), why it worked, the tools, and links to the previous/next level. **The flag stays hidden behind a Reveal flag button.** Writeups are added by a GitHub form and a team review (see *CTF writeup submissions* below); the 3 writeups marked **Sample** are demo content.

### Admin mode (optional)
Set `ADMIN_KEY` (see below) and an **Admin** toggle appears at the top right. When it's on:
- **Delete** buttons on exhibits, invites, opportunities, comments and replies, each with an inline confirmation. Deleted things go to the **Trash** (`?page=trash`) and can be restored. Deleting an exhibit also makes the agent forget that repo, so submitting it again runs the agent from scratch.
- **Add to feed** (`?page=admin`) to post a new opportunity.
- **Telegram drafts** (`?page=telegram`): events posted in our Telegram channel go into the feed automatically; posts that look like ads wait here for an admin.
- **Demo state** on Find teammates: **Save** the current invites, then **Revert** after a rehearsal (undoes "I'm interested" sends, deletes and new posts).

---

## Run it on your computer

Needs **Python 3.12+**.

```bash
git clone https://github.com/cheekylizzy123/TAISP-all-in-one.git
cd TAISP-all-in-one
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
.venv/bin/streamlit run app.py
```

Open **http://localhost:8501**. Stop it with Ctrl+C. After changing code, stop and start it again.

Out of the box it runs in **mock mode**: no keys, no cost, everything clickable. The agent replays a recorded run (upload `data/mock/screenshot.png` as the screenshot to match it), and the AI chat shows hand-written explanations.

---

## Add your own keys (live mode)

All settings live in **`.env`** (copied from `.env.example`, which explains each line). `.env` is in `.gitignore`: **never commit it**, and never paste keys into code.

| Setting | What it's for | Where to get it |
|---|---|---|
| `ANTHROPIC_API_KEY` | The repo agent (Claude Sonnet) and the AI chat (Claude Haiku) | [console.anthropic.com](https://console.anthropic.com) → API Keys → Create Key (starts with `sk-ant-`) |
| `GITHUB_TOKEN` | Optional. Raises GitHub's limit from 60 to 5,000 requests/hour for reading repos | [github.com/settings/tokens](https://github.com/settings/tokens) → Fine-grained token, read-only access to public repositories, no other permissions |
| `USE_MOCK` | `true` = mock mode (default, free). `false` = live mode | |
| `ADMIN_KEY` | Optional. Turns on admin mode. Use a long random secret, e.g. `python3 -c "import secrets; print(secrets.token_urlsafe(24))"` | |
| `TELEGRAM_CHANNEL` | Optional. The public Telegram channel whose event posts go into the opportunity feed (likely ads are held). The sync reads its public page, no token needed | The channel's username, e.g. `@EventSonar` |

To go live:
1. Paste your Claude key after `ANTHROPIC_API_KEY=` (and optionally your GitHub token).
2. Change `USE_MOCK=true` to **`USE_MOCK=false`**.
3. Restart the app.

Each live submission costs a few cents; the review screen shows the exact cost, and every API call is logged to `data/usage.jsonl` (not committed). If the API or Wi-Fi fails during a live run, the app falls back to the recorded mock run.

To go back to free mock mode, set `USE_MOCK=true` and restart.

---

## Deploy on Streamlit Community Cloud

1. Push the repo to GitHub, then go to [share.streamlit.io](https://share.streamlit.io) and sign in with GitHub.
2. **Create app** → this repo, branch `main`, main file `app.py`, pick a URL.
3. **Advanced settings**: choose the newest Python offered (3.12+), and paste your settings under **Secrets** in TOML (quotes around every value). They reach the app like `.env` does:
   ```toml
   ANTHROPIC_API_KEY = "sk-ant-..."
   GITHUB_TOKEN = "github_pat_..."
   USE_MOCK = "false"
   ADMIN_KEY = "a-long-random-secret"
   ```
   Leave them out to deploy in mock mode.
4. **Deploy**. Pushing to `main` later updates the app.

Good to know: the hosted app's files reset whenever it restarts or wakes from sleep, so anything submitted, posted or deleted there is temporary (what's in GitHub always comes back). The app sleeps when nobody visits for a while; open it a few minutes before a demo.

---

## CTF writeup submissions (GitHub)

Writeups don't go through the website: teams submit them on GitHub, and every one is reviewed in a pull request before it reaches the site. Writeups are saved as files in `data/ctf/` in the repo, so they survive Streamlit Cloud restarts.

1. A team opens **Issues → New issue → CTF writeup** and fills in the form (names, competition, level, title, category, link to a public GitHub repo/folder/.md file with their writeup).
2. The **checker** (`.github/workflows/ctf-check.yml`) replies within a minute: ✅ and the `ready-for-review` label, or ❌ with what to fix and `needs-changes`. It checks the link, duplicates and obvious leaked keys.
3. A maintainer adds the **`approved`** label (click 1). The **draft bot** (`.github/workflows/ctf-approved.yml`) checks again, turns the writeup into `data/ctf/<slug>.json` and opens a **draft pull request** with a review checklist.
4. The team checks and edits the file in the pull request, then merges it (click 2). Streamlit Cloud redeploys and the writeup appears.

**One-time setup on the repo:** create the labels `ctf-submission` and `approved`; in Settings → Actions → General tick *Allow GitHub Actions to create and approve pull requests*; optionally add an `ANTHROPIC_API_KEY` repository secret. Without the key the bot makes a simple no-AI draft (README sections become steps), which the reviewer tidies up. To show the **Submit a writeup** button, set `CTF_SUBMIT_URL` (for example `https://github.com/<owner>/TAISP-archives/issues/new?template=ctf-writeup.yml`) as an environment variable or a top-level Streamlit secret.

The bots only read the text of README/.md files and never run code from a submission. The issue text reaches them as data (an environment variable), not as part of a command.

---

## Privacy and safety

- **No code from submitted repos is ever executed.** The agent only reads text through the GitHub API, and the model never writes code excerpts (they're cut from the real files).
- **Telegram usernames** are shown only to the person who posted the invite, and are deleted with the invite.
- **Ownership without accounts**: the browser that publishes an exhibit or posts an invite keeps a secret key in a cookie (only its hash is stored), which is what shows Edit, Your submissions and the inbox. There's no login yet, so it's per browser.
- **Admin mode** only exists when `ADMIN_KEY` is set; the browser keeps an HMAC of it in a session cookie, never the key itself.
- All user text is escaped before it's shown.

---

> **Placeholder mode:** the app currently never calls Claude or GitHub (`REAL_APIS = False` in `api_mode.py`), so the repo agent and AI chat show recorded sample results. To use the real services, add new keys to `.env`, set `USE_MOCK=false` and set `REAL_APIS = True`.

## Project structure

| File | What it does |
|---|---|
| `app.py` | Router and the top bar on every page |
| `home_page.py`, `robot.py` | Home: opportunity feed, Your activity with the robot, doors |
| `teammates_page.py`, `invites.py`, `inbox_page.py` | Find teammates, I'm interested, the poster's inbox |
| `opportunities.py`, `admin_page.py` | Opportunity data (types, difficulty, tracks); Add to feed |
| `gallery.py` | Hackathon Wins: search, filters, cards |
| `exhibit_page.py`, `templates/exhibit.html` | The exhibit (all interaction in one HTML/JS template), discussion, owner edit screen |
| `ai_chat.py` | Builder mode AI chat (Claude Haiku, first explanation cached per pin) |
| `submit_page.py`, `editor.py`, `pin_editor.py` | Submit flow, review/edit screen, draggable pins |
| `agent.py`, `github_repo.py`, `code_files.py` | Repo agent, read-only GitHub client, cached source files |
| `exhibits.py`, `ownership.py`, `mine_page.py` | Exhibit data, comments, ownership cookie, Your submissions |
| `admin.py`, `trash.py`, `trash_page.py` | Admin mode, Trash with restore |
| `ui.py`, `.streamlit/config.toml` | The "TAISP Sticker" look (purple, maroon, orange, peach; Archivo Black / Inter / JetBrains Mono) |
| `data/exhibits/`, `data/screenshots/` | One JSON per exhibit + its images |
| `data/opportunities/`, `data/invites/` | Feed, open invites |
| `data/mock/` | Recorded agent runs for mock mode and the fallback |
| `data/cache/` | The agent's cached drafts and the source files it read |

### Scripts
- `.venv/bin/python scripts/telegram_sync.py`: adds new Telegram event posts to the feed. On GitHub it runs hourly by itself (`.github/workflows/telegram-sync.yml`, once it's on `main`), committing new posts so the hosted app updates.
- `.venv/bin/python scripts/check_telegram.py`: checks the Telegram feed with sample posts.
- `.venv/bin/python scripts/check_exhibits.py`: checks every exhibit (code line references, pin positions, images, comment tags).
- `.venv/bin/python scripts/make_screenshots.py`: redraws the images mock mode uses (`data/mock/`).
- `.venv/bin/python scripts/migrate_v2.py`: upgrades older data files to the current format.
- `.venv/bin/python scripts/owner_link.py <slug> "Name"`: admin recovery, prints a link that gives one browser edit access to an exhibit.

More detail for contributors: [CLAUDE.md](CLAUDE.md) (full spec, data shapes, design rules) and [TESTING.md](TESTING.md) (manual test checklist).

---

## Known limitations

- No real login yet: ownership, invites and the bell are per browser.
- Open Projects is a "Coming soon" page; the opportunity feed has no Telegram sync yet.
- Key results on exhibits are self-reported by the builders.
- New versions of an exhibit can only be added by editing its JSON.
