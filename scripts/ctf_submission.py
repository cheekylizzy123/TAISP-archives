"""Shared helpers for the CTF writeup bots (scripts/ctf_check.py and scripts/ctf_agent.py).

These run inside GitHub Actions, not in the Streamlit app. Everything from the issue and the submitted repo is
untrusted text: it's read and parsed, never executed, and only the text of README/.md files is downloaded.
"""
import base64
import json
import os
import re
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import ctf  # noqa: E402  (the app's own loader: same rules for what a writeup may contain)

API = "https://api.github.com"
TIMEOUT = 20
MAX_FILES = 6            # README + up to 5 other .md files from the linked folder
MAX_BYTES = 60_000       # total text read from the repo

# The issue form's labels (must match .github/ISSUE_TEMPLATE/ctf-writeup.yml) -> our field names.
FORM_FIELDS = {
    "Team or solver names": "solvers",
    "Competition": "competition",
    "Level or challenge number": "level",
    "Challenge title": "title",
    "Category": "category",
    "Writeup link": "link",
    "Checks": "checks",
}

# Things that look like real secrets. Only the kind and file are reported, never the value.
SECRET_PATTERNS = {
    "Anthropic API key": r"sk-ant-[A-Za-z0-9_\-]{20,}",
    "OpenAI-style API key": r"\bsk-(?:proj-)?[A-Za-z0-9]{32,}",
    "GitHub token": r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,})",
    "AWS access key": r"\bAKIA[0-9A-Z]{16}\b",
    "Google API key": r"\bAIza[0-9A-Za-z_\-]{35}\b",
    "Slack token": r"\bxox[abprs]-[A-Za-z0-9\-]{10,}",
    "Private key": r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----",
}

LINK_RE = re.compile(
    r"^https?://(?:www\.)?github\.com/([A-Za-z0-9-]{1,39})/([A-Za-z0-9._-]{1,100}?)(?:\.git)?"
    r"(?:/(?:tree|blob)/([^/\s]+)(/[^\s?#]*)?)?/?$")


# ---------- the issue form ----------

def parse_issue_form(body):
    """GitHub turns a form issue into '### Label\\n\\nvalue' blocks. Returns {field: value} (empty -> '')."""
    out = {v: "" for v in FORM_FIELDS.values()}
    for block in re.split(r"^### ", body or "", flags=re.M)[1:]:
        label, _, value = block.partition("\n")
        key = FORM_FIELDS.get(label.strip())
        if key:
            value = value.strip()
            out[key] = "" if value == "_No response_" else value
    return out


def checks_ticked(checks_text):
    """All three required boxes ticked ('- [X] ...')."""
    return len(re.findall(r"^- \[[xX]\]", checks_text or "", flags=re.M)) >= 3


def form_problems(f):
    """Plain-English problems with the form itself (before looking at the repo)."""
    problems = []
    missing = [label for key, label in (("solvers", "team or solver names"), ("competition", "competition"),
                                        ("title", "challenge title"), ("category", "category"), ("link", "writeup link"))
               if not f[key]]
    if missing:
        problems.append("Please fill in: " + ", ".join(missing) + ".")
    if f["category"] and f["category"] not in ctf.CATEGORIES:
        problems.append(f"Category must be one of: {', '.join(ctf.CATEGORIES)}.")
    if f["level"] and not f["level"].isdigit():
        problems.append("Level should be just a number (or left empty).")
    if not checks_ticked(f["checks"]):
        problems.append("Please tick all three checks.")
    if f["link"] and not parse_link(f["link"]):
        problems.append("The writeup link must be a GitHub repo, or a folder or .md file inside one "
                        "(like `https://github.com/name/repo/tree/main/folder`).")
    return problems


# ---------- the writeup link ----------

def parse_link(url):
    """{'owner','repo','ref','path','url','key'} for a github.com repo/folder/file link, else None.
    url keeps the original letter case (folder names are case-sensitive); key is lowercase, for spotting duplicates."""
    m = LINK_RE.match((url or "").strip())
    if not m:
        return None
    owner, repo, ref, path = m.group(1), m.group(2), m.group(3) or "", (m.group(4) or "").strip("/")
    norm = f"https://github.com/{owner}/{repo}" + (f"/tree/{ref}/{path}" if ref and path else f"/tree/{ref}" if ref else "")
    norm = norm.rstrip("/")
    return {"owner": owner, "repo": repo, "ref": ref, "path": path, "url": norm, "key": norm.lower()}


def _session():
    s = requests.Session()
    s.headers["Accept"] = "application/vnd.github+json"
    if os.getenv("GITHUB_TOKEN"):
        s.headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    return s


def repo_info(link, s=None):
    """The repo's metadata if it's public, else raises ValueError with a friendly message."""
    s = s or _session()
    r = s.get(f"{API}/repos/{link['owner']}/{link['repo']}", timeout=TIMEOUT)
    if r.status_code == 404:
        raise ValueError("That repo doesn't exist or isn't public. Make it public, then edit this issue.")
    r.raise_for_status()
    info = r.json()
    if info.get("private"):
        raise ValueError("That repo is private. Make it public, then edit this issue.")
    return info


def _get_text(s, link, ref, path):
    r = s.get(f"{API}/repos/{link['owner']}/{link['repo']}/contents/{path}", params={"ref": ref}, timeout=TIMEOUT)
    r.raise_for_status()
    data = r.json()
    if isinstance(data, dict) and data.get("encoding") == "base64":
        return base64.b64decode(data["content"]).decode("utf-8", errors="replace")
    return ""


def fetch_writeup_text(link, s=None):
    """[(path, text)] of the README and other .md files at the link (a file link -> just that file). Text only."""
    s = s or _session()
    info = repo_info(link, s)
    ref = link["ref"] or info.get("default_branch") or "main"
    path = link["path"]
    if path.lower().endswith((".md", ".markdown", ".txt")):
        return [(path, _get_text(s, link, ref, path)[:MAX_BYTES])]
    r = s.get(f"{API}/repos/{link['owner']}/{link['repo']}/contents/{path}", params={"ref": ref}, timeout=TIMEOUT)
    if r.status_code == 404:
        raise ValueError("That folder or branch wasn't found in the repo.")
    r.raise_for_status()
    entries = [e for e in r.json() if isinstance(e, dict) and e.get("type") == "file"
               and e["name"].lower().endswith((".md", ".markdown"))]
    entries.sort(key=lambda e: (not e["name"].lower().startswith("readme"), e["name"].lower()))
    out, used = [], 0
    for e in entries[:MAX_FILES]:
        text = _get_text(s, link, ref, e["path"])[: MAX_BYTES - used]
        out.append((e["path"], text))
        used += len(text)
        if used >= MAX_BYTES:
            break
    if not out:
        raise ValueError("No README or .md file was found at that link. Put the writeup in a README.md there.")
    return out


def find_secrets(files):
    """[(path, kind)] for anything that looks like a real key or password file. Never returns the secret itself."""
    found = []
    for path, text in files:
        for kind, pattern in SECRET_PATTERNS.items():
            if re.search(pattern, text):
                found.append((path, kind))
    return found


# ---------- duplicates ----------

def existing_links():
    """Duplicate keys of writeups already on the site (data/ctf/*.json)."""
    links = set()
    for p in ctf.CTF_DIR.glob("*.json"):
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for k in ("repo_url", "source_url"):
            if (link := parse_link(raw.get(k) or "")):
                links.add(link["key"])
    return links


def other_open_issues_with(link, this_number, s=None):
    """Numbers of other open CTF submissions with the same link (needs GITHUB_REPOSITORY)."""
    repo = os.getenv("GITHUB_REPOSITORY")
    if not repo:
        return []
    s = s or _session()
    r = s.get(f"{API}/repos/{repo}/issues", params={"labels": "ctf-submission", "state": "open", "per_page": 100}, timeout=TIMEOUT)
    r.raise_for_status()
    dupes = []
    for issue in r.json():
        if issue.get("pull_request") or issue["number"] == this_number:
            continue
        other = parse_link(parse_issue_form(issue.get("body") or "")["link"])
        if other and other["key"] == link["key"]:
            dupes.append(issue["number"])
    return dupes


# ---------- talking back on the issue ----------

def comment(number, text, s=None):
    repo = os.getenv("GITHUB_REPOSITORY")
    if not repo:
        print(f"--- comment on #{number} (dry run) ---\n{text}\n---")
        return
    s = s or _session()
    s.post(f"{API}/repos/{repo}/issues/{number}/comments", json={"body": text}, timeout=TIMEOUT).raise_for_status()


def set_labels(number, add=(), remove=(), s=None):
    repo = os.getenv("GITHUB_REPOSITORY")
    if not repo:
        print(f"--- labels on #{number} (dry run): +{list(add)} -{list(remove)} ---")
        return
    s = s or _session()
    for name in remove:
        s.delete(f"{API}/repos/{repo}/issues/{number}/labels/{name}", timeout=TIMEOUT)  # 404 if absent: fine
    if add:
        s.post(f"{API}/repos/{repo}/issues/{number}/labels", json={"labels": list(add)}, timeout=TIMEOUT).raise_for_status()


def issue_from_env():
    """(number, body) from the Actions environment (set by the workflow from the event, as env vars)."""
    return int(os.environ["ISSUE_NUMBER"]), os.environ.get("ISSUE_BODY", "")


def check_submission(number, body, s=None):
    """Every check in one place: returns (form, link, files, problems). Used by the checker AND again by the agent,
    so an issue edited after it was checked is checked again before anything is drafted."""
    s = s or _session()
    f = parse_issue_form(body)
    problems = form_problems(f)
    link = parse_link(f["link"]) if f["link"] else None
    files = []
    if link and not problems:
        if link["key"] in existing_links():
            problems.append("This writeup is already on the site.")
        dupes = other_open_issues_with(link, number, s)
        if dupes:
            problems.append("The same link is already submitted in " + ", ".join(f"#{n}" for n in dupes) + ".")
        try:
            files = fetch_writeup_text(link, s)
        except ValueError as e:
            problems.append(str(e))
        except requests.RequestException:
            problems.append("GitHub couldn't be reached to read the writeup. A maintainer can re-run the check.")
        secrets = find_secrets(files)
        for path, kind in secrets:
            problems.append(f"`{path}` seems to contain something that looks like a secret ({kind}). Remove it (and revoke it), then edit this issue.")
    return f, link, files, problems
