r"""Build the GitHub Pages preview from develop and publish it, in one command:

    .venv\Scripts\python scripts\publish_pages.py

Needs Docker's MySQL running, with the local database migrated. It stops unless develop is
checked out, with everything committed and pushed, so the preview can always be built again from
the repository. Then it:

1. builds the site into a temporary folder (scripts/build_pages.py, which checks it);
2. puts a build stamp on every page, <meta name="build" content="COMMIT TIME">: the develop
   commit and the time (UTC). It checks that the stamp is there, that the static files are exactly
   those in Git, and that nothing is open to search engines;
3. commits the folder as the whole content of the gh-pages branch, on top of what is there, and
   pushes it (never forced, and nothing else is pushed);
4. waits until the live site serves that exact stamp, for up to 5 minutes. It ends with an error
   if it doesn't. GitHub puts all pages live together, so the home page's stamp is enough.

Run again from the same commit, it builds and pushes nothing: it only checks the live site.

--dry-run stops after step 2 and pushes nothing. The project folder and its branches stay as
they are.
"""

import argparse
import http.client
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
URL = "https://amal-davis.github.io/QNC-ECOM-WEB/"
WAIT = 5 * 60  # seconds for GitHub to serve the new version
PAUSE = 5  # seconds between looks
STAMP = re.compile(r'<meta name="build" content="([^"]*)">')


def git(*args, env=None):
    result = subprocess.run(
        ["git", *args],
        cwd=BASE_DIR,
        env=os.environ | (env or {}),
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode:
        raise SystemExit(f"git {args[0]} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def problem(branch, changes, head, pushed):
    """Why this copy of the project must not be published, or None."""
    if branch != "develop":
        return f"Switch to develop first (this is {branch})."
    if changes:
        return f"Some changes are not committed:\n{changes}"
    if head != pushed:
        return "develop is not the same as origin/develop. Pull or push it first."
    return None


def new_stamp(head):
    return f"{head} {datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}"


def stamp_in(html):
    """The build stamp of a page, or "" if it has none."""
    found = STAMP.search(html)
    return found[1] if found else ""


def add_stamp(site, stamp):
    """The stamp on every page, first in its <head>."""
    for page in site.rglob("*.html"):
        html = page.read_bytes().decode("utf-8")
        html = html.replace("<head>", f'<head>\n<meta name="build" content="{stamp}">', 1)
        page.write_bytes(html.encode("utf-8"))


def check_files(site, stamp):
    """Only what Git has, and noindex and the build stamp on every page."""
    tracked = set(git("-c", "core.quotepath=off", "ls-files", "static").splitlines())
    copied = {p.relative_to(site).as_posix() for p in (site / "static").rglob("*") if p.is_file()}
    if copied != tracked:
        raise SystemExit(f"static/ is not as in Git: {sorted(copied ^ tracked)[:10]}")
    for page in site.rglob("*.html"):
        html = page.read_text(encoding="utf-8")
        if 'content="noindex, nofollow"' not in html:
            raise SystemExit(f"No noindex tag: {page.relative_to(site)}")
        if stamp_in(html) != stamp:
            raise SystemExit(f"No build stamp: {page.relative_to(site)}")


def commit(site, index, head):
    """The site as a commit on top of origin/gh-pages."""
    # Its own index file, so the project's index and folder are not touched.
    env = {"GIT_INDEX_FILE": str(index)}
    # The same line endings from any computer.
    line_endings = ("-c", "core.autocrlf=input", "-c", "core.safecrlf=false")
    git(f"--work-tree={site}", *line_endings, "add", "--all", "--force", ".", env=env)
    tree = git("write-tree", env=env)
    message = f"Design preview for GitHub Pages (built from {head[:7]} by scripts/publish_pages.py)"
    return git("commit-tree", tree, "-p", "origin/gh-pages", "-m", message)


def live_stamp():
    """The stamp the live home page has now, "" if it has none, or None if it can't be read."""
    # A new address each time, so no copy on the way is used.
    request = f"{URL}?v={time.time_ns()}"
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return stamp_in(response.read().decode("utf-8"))
    except (OSError, http.client.HTTPException):
        return None


def wait_until_live(stamp):
    """Returns once the live site serves this exact stamp. Stops with an error after WAIT."""
    end = time.monotonic() + WAIT
    while (found := live_stamp()) != stamp:
        if time.monotonic() >= end:
            now = "could not be read" if found is None else f"has the stamp: {found or 'none'}"
            raise SystemExit(
                f"Timed out after {WAIT // 60} minutes. The new version is pushed, but it is not "
                f"live yet.\n  Expected stamp: {stamp}\n  The live site {now}\n"
                "See the repository's Actions tab on GitHub (pages build and deployment), then "
                "run this again: from the same commit it only checks the live site."
            )
        time.sleep(PAUSE)


def main():
    parser = argparse.ArgumentParser(description="Build the Pages preview and publish it.")
    parser.add_argument("--dry-run", action="store_true", help="build and check, push nothing")
    options = parser.parse_args()
    git("fetch", "origin", "develop", "gh-pages")
    head = git("rev-parse", "HEAD")
    wrong = problem(
        git("branch", "--show-current"),
        git("status", "--porcelain"),
        head,
        git("rev-parse", "origin/develop"),
    )
    if wrong:
        raise SystemExit(wrong)
    pushed = stamp_in(git("show", "origin/gh-pages:index.html"))
    if pushed.startswith(f"{head} ") and not options.dry_run:
        print("This commit is already pushed to gh-pages. Checking the live site...")
        wait_until_live(pushed)
        print(f"Live: {URL} ({pushed})")
        return
    with tempfile.TemporaryDirectory(prefix="qnc_pages_") as folder:
        site = Path(folder) / "site"
        subprocess.run(
            [sys.executable, str(BASE_DIR / "scripts" / "build_pages.py"), str(site)],
            cwd=BASE_DIR,
            check=True,
        )
        stamp = new_stamp(head)
        add_stamp(site, stamp)
        check_files(site, stamp)
        if options.dry_run:
            print("Dry run: built and checked. Nothing was pushed.")
            return
        new = commit(site, Path(folder) / "index", head)
        git("push", "origin", f"{new}:refs/heads/gh-pages")
        print(f"Pushed {new[:7]} to gh-pages. Waiting for GitHub to serve it...", flush=True)
        wait_until_live(stamp)
        print(f"Live: {URL} ({stamp})")


if __name__ == "__main__":
    main()
