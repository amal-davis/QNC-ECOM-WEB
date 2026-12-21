"""Export the home page as a static draft for GitHub Pages.

Run from the project folder, with Docker's MySQL and Redis running:

    .venv\\Scripts\\python scripts\\export_static.py OUTPUT_FOLDER

OUTPUT_FOLDER must be outside the project folder. The script:

1. renders / with Django's test client and dev settings (the local database's SiteSettings);
2. rewrites every root path (/static/..., /shop/, /#visit) to a relative one, so the page
   works wherever it is served, such as https://<account>.github.io/<repo-name>/;
3. adds <meta name="robots" content="noindex, nofollow"> so search engines skip the draft;
4. copies only the static files the page uses: those named in the HTML, and the fonts and
   pictures named by url() in its CSS;
5. checks that nothing private got in (.env, CLAUDE.md, PDFs, private_media, admin files,
   docs, Python files), and stops with an error if anything did.

Only the home page is exported. Its links to other pages (/shop/, /about/ and so on) go to
pages that are not in the export. Nothing is added above the fixed header.

To publish, make OUTPUT_FOLDER the only content of the gh-pages branch (see README.md).
"""

import argparse
import os
import re
import shutil
import sys
from pathlib import Path, PurePosixPath

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
ROBOTS = '<meta name="robots" content="noindex, nofollow">'

# Never in an export, whatever a page names.
FORBIDDEN = re.compile(
    r"(^|/)(\.env[^/]*|CLAUDE\.md|private_media|admin|docs|\.git)(/|$)|\.(pdf|py|sql|gz|zip)$",
    re.IGNORECASE,
)


def relative_paths(html):
    """Root paths to relative ones, for a page at the top of the site."""
    # Attributes holding one URL: "/" becomes "./", "/x" becomes "x". Not "//host".
    html = re.sub(
        r'(\b(?:href|src|action|poster|data-[a-z-]+)=")/(?!/)([^"]*)"',
        lambda m: (
            f'{m.group(1)}{m.group(2) or "./"}"'
            if not m.group(2).startswith("#")
            else f'{m.group(1)}./{m.group(2)}"'
        ),
        html,
    )
    # Lists (srcset), inline styles and inline JSON.
    html = re.sub(r'([\s,("\'])/static/', r"\1static/", html)
    return re.sub(r"(&quot;)/static/", r"\1static/", html)


def add_robots(html):
    if ROBOTS in html:
        return html
    return html.replace("<head>", "<head>\n" + ROBOTS, 1)


def static_files_used(html):
    """Static files (relative to static/) named in the page, and those their CSS names."""
    found = set(re.findall(r"(?<![\w/])static/([\w./-]+\.\w+)", html))
    queue = [name for name in found if name.endswith(".css")]
    while queue:
        css_name = queue.pop()
        css = (STATIC_DIR / css_name).read_text(encoding="utf-8")
        for ref in re.findall(r"url\(\s*['\"]?([^'\")]+)['\"]?\s*\)", css):
            if ref.startswith(("data:", "http:", "https:", "#")):
                continue
            name = str(PurePosixPath(css_name).parent / ref)
            parts = []
            for part in name.split("/"):
                if part == "..":
                    parts.pop()
                elif part not in ("", "."):
                    parts.append(part)
            name = "/".join(parts)
            if name not in found:
                found.add(name)
                if name.endswith(".css"):
                    queue.append(name)
    return sorted(found)


def render_home():
    from django.test import Client

    response = Client(HTTP_HOST="localhost").get("/")
    if response.status_code != 200:
        raise SystemExit(f"/ returned {response.status_code}")
    return response.content.decode()


def export(out):
    out = Path(out).resolve()
    if out == BASE_DIR or BASE_DIR in out.parents:
        raise SystemExit("Choose an output folder outside the project folder.")
    html = add_robots(relative_paths(render_home()))
    names = static_files_used(html)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    (out / "index.html").write_text(html, encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    for name in names:
        source = (STATIC_DIR / name).resolve()
        if STATIC_DIR.resolve() not in source.parents or not source.is_file():
            raise SystemExit(f"Not a static file: {name}")
        target = out / "static" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    written = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
    leaked = [name for name in written if FORBIDDEN.search(name)]
    if leaked:
        shutil.rmtree(out)
        raise SystemExit(f"Stopped: private files in the export: {leaked}")
    return written


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(BASE_DIR))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
    import django

    django.setup()
    written = export(args.out)
    print(f"Exported {len(written)} files to {args.out.resolve()}")


if __name__ == "__main__":
    main()
