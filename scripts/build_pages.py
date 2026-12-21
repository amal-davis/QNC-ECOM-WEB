"""Build a static preview of the site for GitHub Pages, to show the client the design.

Run from the project folder, with Docker's MySQL and Redis running:

    .venv\\Scripts\\python scripts\\build_pages.py OUTPUT_FOLDER [--base /QNC-ECOM-WEB/]

It renders every page reachable from the home page (and /ui/) with Django's test client and
dev settings, using the local database's SiteSettings, and writes each as
<path>/index.html, plus 404.html. It copies static/ and rewrites root links such as
/shop/ and /static/... to start with --base, the Pages project path. Every page gets a
noindex tag and a "Design preview" note under the footer, because a Pages site is public.
Nothing is added above the header: it is fixed, so anything there would show as a gap
under it.

A preview only: there is no server behind it, so search, login, the cart, forms and the
admin do not work, and pages not built yet show the coming-soon page or the 404 page.
"""

import argparse
import os
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import urldefrag, urlsplit

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

import django  # noqa: E402

django.setup()

from django.test import Client  # noqa: E402

START = ["/", "/ui/"]
SKIP_PREFIXES = ("/static/", "/media/", "/admin", "/planner/", "/api/", "/healthz/")
# Under the footer, never above the header (see the docstring).
NOTICE = (
    '<p style="margin:0;background:#16283A;color:#fff;font:500 14px/1.4 system-ui,sans-serif;'
    'padding:6px 12px;text-align:center">Design preview with sample content. '
    "Search, sign-in, the cart and forms do not work here.</p>"
)


def internal_links(html):
    for href in re.findall(r'<a\b[^>]*\bhref="([^"]+)"', html):
        path = urldefrag(href)[0]
        if not path.startswith("/") or path.startswith("//") or "?" in path:
            continue
        if path.startswith(SKIP_PREFIXES):
            continue
        yield path


def rewrite(html, base):
    """Make root links start with base (such as /QNC-ECOM-WEB/)."""
    prefix = base.rstrip("/")
    # Attributes holding one URL.
    html = re.sub(r'(\b(?:href|src|action|poster|data-[a-z-]+)=")/(?!/)', rf"\1{prefix}/", html)
    # srcset and sizes lists, and URLs inside inline JSON or styles.
    html = re.sub(r'([\s,("\'])/static/', rf"\1{prefix}/static/", html)
    html = re.sub(r"(&quot;)/static/", rf"\1{prefix}/static/", html)
    return html.replace(f"{prefix}{prefix}/", f"{prefix}/")


def finish(html, base):
    html = rewrite(html, base)
    html = html.replace("<head>", '<head>\n<meta name="robots" content="noindex, nofollow">', 1)
    html = html.replace("</footer>", "</footer>" + NOTICE, 1)
    return html


def build(out, base):
    client = Client(HTTP_HOST="localhost")
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    seen, queue, built = set(), list(START), []
    while queue:
        path = queue.pop(0)
        if path in seen:
            continue
        seen.add(path)
        response = client.get(path)
        if response.status_code != 200 or "text/html" not in response.get("Content-Type", ""):
            continue
        html = response.content.decode()
        queue.extend(link for link in internal_links(html) if link not in seen)
        target = out / urlsplit(path).path.strip("/") / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(finish(html, base), encoding="utf-8")
        built.append(path)
    missing = client.get("/this-page-does-not-exist/")
    (out / "404.html").write_text(finish(missing.content.decode(), base), encoding="utf-8")
    shutil.copytree(BASE_DIR / "static", out / "static")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    (out / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
    return built


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--base", default="/QNC-ECOM-WEB/")
    args = parser.parse_args()
    built = build(args.out.resolve(), args.base)
    print(f"Built {len(built)} pages and 404.html in {args.out}")
    for path in built:
        print("  " + path)


if __name__ == "__main__":
    main()
