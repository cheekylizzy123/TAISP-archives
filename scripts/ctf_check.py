"""Checker bot: runs when a CTF writeup issue is opened or edited (.github/workflows/ctf-check.yml).

Checks the form, that the link is a public GitHub repo/folder/.md file with a README or .md writeup, that it isn't
already on the site or submitted in another open issue, and that the text has no obvious API keys or private keys.
Replies on the issue and sets the label: ready-for-review (a maintainer can add "approved") or needs-changes.

Try it locally (prints instead of posting):
  ISSUE_NUMBER=1 ISSUE_BODY="$(cat issue.md)" python scripts/ctf_check.py
"""
import ctf_submission as cs

READY, NEEDS = "ready-for-review", "needs-changes"


def main():
    number, body = cs.issue_from_env()
    f, link, files, problems = cs.check_submission(number, body)
    if problems:
        cs.comment(number, "### ❌ A few things to fix\n\n" + "\n".join(f"- {p}" for p in problems)
                   + "\n\nEdit this issue when they're fixed, and the check runs again.")
        cs.set_labels(number, add=[NEEDS], remove=[READY])
        return
    read = ", ".join(f"`{p}`" for p, _ in files)
    cs.comment(number, f"### ✅ Looks good\n\n- Link: {link['url']}\n- Writeup found: {read}\n"
                       f"- No duplicates and no leaked keys found\n\n"
                       f"A maintainer will review it. Adding the **approved** label drafts the page for the site "
                       f"as a pull request.")
    cs.set_labels(number, add=[READY], remove=[NEEDS])


if __name__ == "__main__":
    main()
