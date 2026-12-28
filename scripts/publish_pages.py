r"""Build the GitHub Pages preview from develop and publish it, in one command:

    .venv\Scripts\python scripts\publish_pages.py

Needs Docker's MySQL running, with the local database migrated. It stops unless develop is
checked out, with everything committed and pushed, so the preview can always be built again from
the repository. Then it:

1. builds the site into a temporary folder (scripts/build_pages.py, which checks it);
2. checks that the static files are exactly those in Git, and nothing is open to search engines;
3. commits the folder as the whole content of the gh-pages branch, on top of what is there, and
   pushes it (never forced, and nothing else is pushed);
4. waits until the live home page is the new one.

--dry-run stops after step 2 and pushes nothing. The project folder and its branches stay as
they are.
"""

import argparse
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
URL = "https://amal-davis.github.io/QNC-ECOM-WEB/"
WAIT = 5 * 60  # seconds for GitHub to serve the new version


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


def check_files(site):
    """Only what Git has, and noindex on every page."""
    tracked = set(git("-c", "core.quotepath=off", "ls-files", "static").splitlines())
    copied = {p.relative_to(site).as_posix() for p in (site / "static").rglob("*") if p.is_file()}
    if copied != tracked:
        raise SystemExit(f"static/ is not as in Git: {sorted(copied ^ tracked)[:10]}")
    for page in site.rglob("*.html"):
        if 'content="noindex, nofollow"' not in page.read_text(encoding="utf-8"):
            raise SystemExit(f"No noindex tag: {page.relative_to(site)}")


def commit(site, index, head):
    """The site as a commit on top of origin/gh-pages, or None if nothing changed."""
    # Its own index file, so the project's index and folder are not touched.
    env = {"GIT_INDEX_FILE": str(index)}
    # The same line endings from any computer.
    line_endings = ("-c", "core.autocrlf=input", "-c", "core.safecrlf=false")
    git(f"--work-tree={site}", *line_endings, "add", "--all", "--force", ".", env=env)
    tree = git("write-tree", env=env)
    if tree == git("rev-parse", "origin/gh-pages^{tree}"):
        return None
    message = f"Design preview for GitHub Pages (built from {head[:7]} by scripts/publish_pages.py)"
    return git("commit-tree", tree, "-p", "origin/gh-pages", "-m", message)


def wait_until_live(new):
    home = git("show", f"{new}:index.html")
    end = time.monotonic() + WAIT
    while time.monotonic() < end:
        try:
            with urllib.request.urlopen(f"{URL}?v={time.time():.0f}", timeout=20) as response:
                if response.read().decode("utf-8").strip() == home:
                    return True
        except OSError:
            pass  # not there yet: ask again
        time.sleep(10)
    return False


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
    with tempfile.TemporaryDirectory(prefix="qnc_pages_") as folder:
        site = Path(folder) / "site"
        subprocess.run(
            [sys.executable, str(BASE_DIR / "scripts" / "build_pages.py"), str(site)],
            cwd=BASE_DIR,
            check=True,
        )
        check_files(site)
        if options.dry_run:
            print("Dry run: built and checked. Nothing was pushed.")
            return
        new = commit(site, Path(folder) / "index", head)
        if new is None:
            print("The live preview is already the same. Nothing was pushed.")
            return
        git("push", "origin", f"{new}:refs/heads/gh-pages")
        print(f"Pushed {new[:7]} to gh-pages. Waiting for GitHub to serve it...")
        if not wait_until_live(new):
            raise SystemExit(f"Pushed, but {URL} still shows the old version. Look again later.")
        print(f"Live: {URL}")


if __name__ == "__main__":
    main()
