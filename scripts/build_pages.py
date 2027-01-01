"""Build a static preview of the site for GitHub Pages, to show the client the design.

Run from the project folder, with Docker's MySQL and Redis running:

    .venv\\Scripts\\python scripts\\build_pages.py OUTPUT_FOLDER [--base /QNC-ECOM-WEB/]

To build and publish in one step, use scripts/publish_pages.py (README.md).

It renders every page reachable from the home page (and /ui/) with Django's test client and
the test settings, whose cache is this process's own. The shop's name, address and phone are the
sample ones in SITE below, not the local database's. It writes each page as
<path>/index.html, plus 404.html. It copies static/ and rewrites root links such as
/shop/ and /static/... to start with --base, the Pages project path. Every page gets a
noindex tag and a "Design preview" note under the footer, because a Pages site is public.
Nothing is added above the header: it is fixed, so anything there would show as a gap
under it.

A preview only: there is no server behind it, so search, login, the cart, forms and the
admin do not work, and pages not built yet show the coming-soon page or the 404 page.

Product pages (/product/<slug>/) are built from the cards' links. Choosing a variant works
there too (static/js/product.js changes the price and URL without the server); only the
no-JavaScript ?variant= form needs the server. Add to cart only shows its panel.

Cart: /cart/ shows the sample cart (cart.sample), and every other page's header an empty
cart. Add to cart only shows its panel, and the cart's buttons change the page only: there
is no server to keep the cart. The coupon row says "Coupons work on the full site." instead
of its form.

Account pages are left out (the user's decision, 23 December 2026): /accounts/ and /account/
are not built, and the links to them, the log in pop-up and the /ui/ section "Account pages" are
taken out. The header's account menu is always the signed-out one, whoever a page was made for:
"Sign in" and "Create an account" are greyed out, with "Sign-in does not work in this preview."
under them, and "Track an order" works.

Home interior pages and Contact: the enquiry form is checked in the browser as on the full site
(static/js/interiors.js), then the page shows "Sample: this enquiry was not sent"
(scripts/pages_enquiry.js). The form has no address and never sends anything, with or without
JavaScript.

Search: /shop/search/ is built as the empty search page, with "Search does not work in this
preview" in place of its box, above the category links. The header's search box goes there.

The preview is always built with sample content and with the planner off, whatever .env says.
The build stops if a Home interior page, Contact or Search is missing, or if it holds a private
file (the list in export_static.py) or a page left out above.

Checkout, sample payment, order confirmation and tracking are built by scripts/pages_orders.py as
a walk-through for one sample customer, without logging in, because account pages are left out.
The answers of each checkout step are recorded in the page and scripts/pages_orders.js replays
them: whatever is typed, the next step shows the sample address and amounts, and nothing is sent.
The /ui/ sections "Checkout" and "Order confirmation and tracking" are taken out.

Shop listings: the numbered pages (?page=N) are built as <path>page/N/ and their links
rewritten to match. Filters and sort need the server, so on Pages they show the unfiltered
page, and a note above the filters says "Filters work on the full site." (Pages only: the
Django page never has it.)
"""

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path
from unittest import mock
from urllib.parse import urldefrag, urlsplit

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.test")
if __name__ == "__main__":
    # Before Django starts: these win over .env and the window's own settings.
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings.test"
    os.environ["PLANNER_ENABLED"] = "False"
    os.environ["SHOW_SAMPLE_CONTENT"] = "True"

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from django.contrib.auth.models import AnonymousUser  # noqa: E402
from django.template.loader import render_to_string  # noqa: E402
from django.test import Client  # noqa: E402

from core.models import SiteSettings  # noqa: E402
from scripts import pages_orders  # noqa: E402
from scripts.export_static import FORBIDDEN  # noqa: E402

# The sample shop shown on every page. In the code, so the preview is the same from any copy of
# the project, whatever the local database or cache holds.
SITE = {
    "business_name": "QNC Interior",
    "address_line1": "Sample Building, MG Road",
    "address_line2": "Near Sample Junction",
    "city": "Kochi",
    "district": "Ernakulam",
    "pincode": "682001",
    "phone": "+91 90000 00000",
    "opening_hours": "Monday to Saturday, 9:30 am to 8 pm",
}
# On the home page, or the build stops: the phone number and the showroom section.
HOME_NEEDS = ('href="tel:+919000000000"', 'id="visit"', SITE["address_line1"])

INTERIORS = [
    "/home-interior/",
    "/home-interior/kitchen/",
    "/home-interior/bedroom/",
    "/home-interior/dining/",
    "/home-interior/living-room/",
]
ABOUT = "/about/"
CONTACT = "/contact/"
SEARCH = "/shop/search/"
POLICIES = [
    "/privacy-policy/",
    "/terms/",
    "/refund-policy/",
    "/shipping-policy/",
    "/warranty/",
    "/dark-patterns-certificate/",
]
START = ["/", "/ui/", *INTERIORS, ABOUT, CONTACT, SEARCH, *POLICIES]
# Never in the preview (see the docstring).
NOT_PUBLIC = (
    "/media/",
    "/admin",
    "/planner/",
    "/api/",
    "/healthz/",
    "/accounts/",
    "/account/",
)
# Not followed: scripts/pages_orders.py builds the order pages.
SKIP_PREFIXES = (*NOT_PUBLIC, "/static/", "/checkout/", "/track/", "/order/")
# Under the footer, never above the header (see the docstring).
NOTICE = (
    '<p style="margin:0;background:#16283A;color:#fff;font:500 14px/1.4 system-ui,sans-serif;'
    'padding:6px 12px;text-align:center">Design preview with sample content. '
    "Search, sign-in, the cart and forms do not work here.</p>"
)


# In place of the cart's coupon form, Pages only.
COUPON = re.compile(r'<details class="coupon".*?</details>', re.S)
COUPON_NOTE = '<p class="coupon__note">Coupons work on the full site.</p>'


# The /ui/ sections on checkout and orders (see the docstring).
UI_ORDERS = re.compile(
    r'  <section class="ui-section" aria-labelledby="ui-checkout">.*?'
    r'(?=  <section class="ui-section" aria-labelledby="ui-footers">)',
    re.S,
)
# Account pages are not in the preview.
UI_ACCOUNT = re.compile(
    r'  <section class="ui-section" aria-labelledby="ui-account">.*?'
    r'(?=  <section class="ui-section" aria-labelledby="ui-checkout">)',
    re.S,
)
AUTH_DIALOG = re.compile(r"<dialog [^>]*data-auth-dialog>.*?</dialog>", re.S)
ACCOUNT_MENU = re.compile(
    r'<div class="account-menu" data-account-menu>.*?aria-controls="([^"]*)-account".*?'
    r"</ul>\s*</div>\s*</div>",
    re.S,
)
MENU_ACCOUNT_LINK = re.compile(
    r'<a class="account-menu__item" role="menuitem" href="/accounts/[^>]*>([^<]*)</a>'
)
MENU_NOTE = (
    '</ul>\n    <p class="muted" style="margin:0;padding:8px 20px;font-size:14px">'
    "Sign-in does not work in this preview.</p>"
)
ACCOUNT_LINK = re.compile(
    r'\s*(?:<li>)?<a [^>]*href="/accounts?/[^>]*>(?:(?!</a>).)*</a>(?:</li>)?', re.S
)
# The checkout, payment and tracking forms: method="dialog", as for the enquiry form below.
ORDER_FORM = re.compile(
    r'(<form [^>]*)method="post" action="/(?:checkout|track)/[^"]*"([^>]*>)(.*?</form>)', re.S
)
ORDER_SCRIPTED = re.compile(r'<form [^>]*method="dialog"[^>]*>')
# At the top of those pages, Pages only.
ORDER_NOTES = {
    pages_orders.CHECKOUT: "This is a sample customer's order. You can change what is typed, but "
    "the next steps always show the sample address and amounts. Nothing is sent or saved.",
    pages_orders.TRACK: "Try order number {number} with {email}. Nothing is sent or saved.",
}


# Above the shop filters, Pages only.
FILTERS_NOTE = '<p class="filters__note">Filters work on the full site.</p>'
# In place of the search page's own box, Pages only.
SEARCH_BOX = re.compile(r'<form class="search-box.*?</form>', re.S)
SEARCH_NOTE = '<p class="shop-head__intro">Search does not work in this preview.</p>'
# The enquiry form on Home interior and Contact (see the docstring). method="dialog" outside a
# <dialog> never sends anything, even without JavaScript.
ENQUIRY = re.compile(r"<form [^>]*data-enquiry-form>(.*?)</form>", re.S)
CSRF_INPUT = re.compile(r'<input type="hidden" name="csrfmiddlewaretoken"[^>]*>')
SEND_AGAIN = re.compile(r'href="[^"]*\?again=1#enquiry"')
PAGE_LINK = re.compile(r'href="\?page=(\d+)"')


def internal_links(html, path="/"):
    # Shop listing pages: ?page=N alone becomes <path>page/N/ (see the docstring).
    if path.startswith("/shop/"):
        for number in PAGE_LINK.findall(html):
            yield page_path(path, number)
    for href in re.findall(r'<a\b[^>]*\bhref="([^"]+)"', html):
        link = urldefrag(href)[0]
        if not link.startswith("/") or link.startswith("//") or "?" in link:
            continue
        if link.startswith(SKIP_PREFIXES):
            continue
        yield link


def listing_path(path):
    """The listing a page/N/ path belongs to: /shop/sofas/page/2/ -> /shop/sofas/."""
    return re.sub(r"page/\d+/$", "", path)


def page_path(path, number):
    base = listing_path(path)
    return base if number == "1" else f"{base}page/{number}/"


def rewrite(html, base):
    """Make root links start with base (such as /QNC-ECOM-WEB/)."""
    prefix = base.rstrip("/")
    # Attributes holding one URL.
    html = re.sub(r'(\b(?:href|src|action|poster|data-[a-z-]+)=")/(?!/)', rf"\1{prefix}/", html)
    # srcset and sizes lists, and URLs inside inline JSON or styles.
    html = re.sub(r'([\s,("\'])/static/', rf"\1{prefix}/static/", html)
    html = re.sub(r"(&quot;)/static/", rf"\1{prefix}/static/", html)
    return html.replace(f"{prefix}{prefix}/", f"{prefix}/")


def static_enquiry(match):
    """The enquiry form for a page without a server, with its thank-you ready beside it."""
    fields = CSRF_INPUT.sub("", match.group(1))
    sent = render_to_string("content/_sent.html", {"site_settings": SiteSettings.load()})
    sent = SEND_AGAIN.sub('href="#enquiry" data-again', sent.strip())
    script = (BASE_DIR / "scripts" / "pages_enquiry.js").read_text(encoding="utf-8")
    return (
        f'<form class="in-form" method="dialog" novalidate data-enquiry-form>{fields}</form>\n'
        f"<template data-sent-template>{sent}</template>\n<script>\n{script}</script>"
    )


def signed_out_menu(match):
    """The account menu of a visitor who is not signed in, without links to account pages."""
    menu = render_to_string(
        "includes/account_menu.html", {"hid": match.group(1), "user": AnonymousUser()}
    )
    menu = MENU_ACCOUNT_LINK.sub(
        r'<span class="account-menu__item" role="menuitem" aria-disabled="true">\1</span>', menu
    )
    return menu.strip().replace("</ul>", MENU_NOTE)


def finish(html, base, path="/"):
    if path.startswith("/shop/"):
        html = PAGE_LINK.sub(lambda m: f'href="{page_path(path, m.group(1))}"', html)
    html = html.replace(
        '<div class="filters__body">', FILTERS_NOTE + '\n    <div class="filters__body">', 1
    )
    html = SEARCH_BOX.sub(SEARCH_NOTE, html)
    html = ENQUIRY.sub(static_enquiry, html)
    html = COUPON.sub(COUPON_NOTE, html)
    html = UI_ACCOUNT.sub("", html)  # before UI_ORDERS, which removes the section it ends at
    html = UI_ORDERS.sub("", html)
    html = re.sub(r'\s*(?:<li>)?<a href="#ui-account">[^<]*</a>(?:</li>)?', "", html)
    html = AUTH_DIALOG.sub("", html)
    html = ACCOUNT_MENU.sub(signed_out_menu, html)  # before the next line, which cuts links
    html = ACCOUNT_LINK.sub("", html)
    html = ORDER_FORM.sub(lambda m: f'{m[1]}method="dialog"{m[2]}{CSRF_INPUT.sub("", m[3])}', html)
    html = rewrite(html, base)
    # The canonical link and breadcrumb data hold full addresses of the test client.
    html = html.replace("http://localhost/", base)
    html = html.replace("<head>", '<head>\n<meta name="robots" content="noindex, nofollow">', 1)
    html = html.replace("</footer>", "</footer>" + NOTICE, 1)
    return html


def order_pages(base):
    """The checkout, payment, order and tracking pages, finished: path to HTML."""
    pages, answers, tracked = pages_orders.render()
    prefix = base.rstrip("/")

    def ready(answer):
        # The answers hold pieces of pages, changed in the same way.
        return {
            key: finish(value, base) if isinstance(value, str) else value
            for key, value in answer.items()
        }

    tracking = {
        "tracked": [{**order, "url": prefix + order["url"]} for order in tracked],
        "notFound": prefix + pages_orders.NOT_FOUND,
    }
    payment = {
        "placed": {m: prefix + pages_orders.placed_path(m) for m in pages_orders.sample.METHODS},
        "failed": prefix + pages_orders.FAILED,
    }
    data = {
        pages_orders.CHECKOUT: {
            "answers": {
                "next": [ready(answer) for answer in answers["next"]],
                "edit": [{k: ready(a) for k, a in group.items()} for group in answers["edit"]],
                "terms": ready(answers["terms"]),
            },
            "pay": prefix + pages_orders.PAY,
        },
        pages_orders.PAY: payment,
        pages_orders.FAILED: payment,
    }
    script = (BASE_DIR / "scripts" / "pages_orders.js").read_text(encoding="utf-8")
    finished = {}
    for path, html in pages.items():
        note = ORDER_NOTES.get(path)
        if note:
            fixed = tracked[1]
            note = note.format(number=fixed["number"], email=fixed["email"])
            strip = f'<p class="co-strip"><span><strong>Preview.</strong> {note}</span></p>'
            if path == pages_orders.TRACK:
                html = html.replace(
                    "</main>",
                    f'<div class="co-page"><div class="container">{strip}</div></div></main>',
                    1,
                )
            else:
                html = html.replace('<div class="co-layout">', strip + '<div class="co-layout">', 1)
        html = finish(html, base, path)
        if ORDER_SCRIPTED.search(html):
            # "<" escaped, so no value can close the script. After finish, which must not
            # change the finished pieces again.
            value = json.dumps(data.get(path, tracking), ensure_ascii=False).replace("<", "\\u003c")
            html = html.replace(
                "</main>",
                "</main>\n"
                f'<script type="application/json" data-pages-orders>{value}</script>\n'
                f"<script>\n{script}</script>",
                1,
            )
        finished[path] = html
    return finished


def check(out, built):
    """Stop if a needed page is missing, or anything is there that must not be public."""
    missing = [
        path
        for path in [*INTERIORS, ABOUT, CONTACT, SEARCH, *POLICIES, *pages_orders.PAGES]
        if path not in built
    ]
    files = [p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()]
    private = [name for name in files if FORBIDDEN.search(name)]
    private += [path for path in built if path.startswith(NOT_PUBLIC)]
    home = (out / "index.html").read_text(encoding="utf-8") if "index.html" in files else ""
    lost = [text for text in HOME_NEEDS if text not in home]
    if missing or private or lost:
        shutil.rmtree(out)
        raise SystemExit(
            f"Stopped. Missing pages: {missing}. Must not be public: {private}. "
            f"Not on the home page: {lost}"
        )


def write(out, path, html):
    target = out / urlsplit(path).path.strip("/") / "index.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html, encoding="utf-8")


def build(out, base):
    if settings.PLANNER_ENABLED or not settings.SHOW_SAMPLE_CONTENT:
        raise SystemExit("Build the preview with PLANNER_ENABLED off and SHOW_SAMPLE_CONTENT on.")
    with mock.patch.object(SiteSettings, "load", return_value=SiteSettings(pk=1, **SITE)):
        return _build(out, base)


def _build(out, base):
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
        number = re.search(r"page/(\d+)/$", path)
        # A new session for every page, so each header shows an empty cart and /cart/ shows
        # the sample cart, whatever order the pages are built in.
        client.cookies.clear()
        response = client.get(listing_path(path) + (f"?page={number.group(1)}" if number else ""))
        if response.status_code != 200 or "text/html" not in response.get("Content-Type", ""):
            continue
        html = response.content.decode()
        queue.extend(link for link in internal_links(html, path) if link not in seen)
        write(out, path, finish(html, base, path))
        built.append(path)
    for path, html in order_pages(base).items():
        write(out, path, html)
        built.append(path)
    missing = client.get("/this-page-does-not-exist/")
    (out / "404.html").write_text(finish(missing.content.decode(), base), encoding="utf-8")
    shutil.copytree(BASE_DIR / "static", out / "static")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    (out / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
    check(out, built)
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
