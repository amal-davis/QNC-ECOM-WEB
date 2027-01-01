"""The space under the fixed header, and the static drafts for GitHub Pages
(scripts/export_static.py and scripts/build_pages.py). No browser: markup and script text."""

import importlib.util
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session

BASE_DIR = Path(settings.BASE_DIR)


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, BASE_DIR / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def before_header(html):
    """Everything between <body> and the fixed header."""
    body = html[html.index("<body") :]
    return body[body.index(">") + 1 : body.index("<header")]


# ---------- The space under the fixed header ----------


def test_header_space_is_measured():
    js = (BASE_DIR / "static" / "js" / "site.js").read_text(encoding="utf-8")
    assert "new window.ResizeObserver(measure).observe(header);" in js
    assert "document.fonts.ready.then(measure);" in js
    assert 'root.style.setProperty("--header-space", box.height + "px");' in js
    # Not while it is the one-row size or the phone search row is open; a width change
    # then drops the old figure.
    assert 'header.classList.contains("is-small")' in js
    assert 'form.classList.contains("is-open")' in js
    assert 'root.style.removeProperty("--header-space");' in js
    assert "setUpHeaderSpace(header, form);\n    update();" in js


def test_header_space_fallbacks_match_the_full_header():
    tokens = (BASE_DIR / "static" / "css" / "tokens.css").read_text(encoding="utf-8")
    assert "--header-space: var(--header-height);" in tokens  # 68 px on phones
    assert "--header-space: calc(var(--header-height) + 3.375rem + 1px);" in tokens  # 147 px
    base = (BASE_DIR / "static" / "css" / "base.css").read_text(encoding="utf-8")
    assert ".js .site-header-space { height: var(--header-space); }" in base


@pytest.mark.django_db
def test_nothing_but_the_skip_link_before_the_header(client):
    html = client.get("/").content.decode()
    tags = re.findall(r"<([a-z]+)\b[^>]*>", before_header(html))
    assert tags == ["a", "div"], tags  # The skip link and .site-header-space.
    assert '<div class="site-header-space"></div>' in before_header(html)


# ---------- scripts/export_static.py ----------


@pytest.fixture
def exported(tmp_path):
    out = tmp_path / "site"
    written = load_script("export_static").export(out)
    return out, written


@pytest.mark.django_db
def test_export_has_relative_paths_and_noindex(tmp_path, settings):
    settings.PLANNER_ENABLED = False  # Before the export, which renders the page.
    out = tmp_path / "site"
    load_script("export_static").export(out)
    html = (out / "index.html").read_text(encoding="utf-8")
    assert html.count('<meta name="robots" content="noindex, nofollow">') == 1
    assert not re.search(r'(?:href|src|action|srcset|data-[a-z-]+)="/(?!/)', html)
    assert not re.search(r"[\s,(]/static/", html)
    assert 'href="./"' in html and 'href="./#design-3d"' in html
    assert '<link rel="stylesheet" href="static/css/base.css">' in html
    # Nothing added above the fixed header.
    tags = re.findall(r"<([a-z]+)\b[^>]*>", before_header(html))
    assert tags == ["a", "div"], tags


@pytest.mark.django_db
def test_export_copies_only_what_the_page_uses(exported):
    out, written = exported
    html = (out / "index.html").read_text(encoding="utf-8")
    named = set(re.findall(r"static/[\w./-]+\.\w+", html))
    for name in named:
        assert (out / name).is_file(), name
    # The fonts come from tokens.css's url().
    assert "static/fonts/archivo/archivo-latin-wdth-normal.woff2" in written
    statics = {name for name in written if name.startswith("static/")}
    fonts = {name for name in statics if name.startswith("static/fonts/")}
    assert statics - fonts <= named
    assert "static/js/reviews.js" in written and "static/css/preview.css" not in written


@pytest.mark.django_db
def test_export_never_holds_private_files(exported):
    _, written = exported
    for name in written:
        assert not re.search(
            r"(^|/)(\.env|CLAUDE\.md|private_media|admin|docs)(/|$)|\.(pdf|py|sql)$", name
        ), name


def test_export_refuses_a_folder_inside_the_project():
    with pytest.raises(SystemExit, match="outside the project"):
        load_script("export_static").export(BASE_DIR / "site_export")


def test_forbidden_pattern():
    forbidden = load_script("export_static").FORBIDDEN
    for name in (
        ".env",
        "static/.env.local",
        "CLAUDE.md",
        "a.pdf",
        "private_media/x.jpg",
        "static/admin/css/base.css",
        "docs/PRD.md",
        "x.py",
    ):
        assert forbidden.search(name), name
    for name in ("index.html", "static/css/base.css", "static/images/sample/c_steel.jpg"):
        assert not forbidden.search(name), name


# ---------- scripts/build_pages.py (the many-page preview) ----------


def test_build_pages_adds_nothing_above_the_header():
    finish = load_script("build_pages").finish
    page = (
        '<html><head></head><body class=""><a class="skip-link" href="#main">Skip</a>'
        '<div class="site-header-space"></div><header class="site-header"></header>'
        "<main></main><footer></footer></body></html>"
    )
    html = finish(page, "/QNC-ECOM-WEB/")
    assert re.findall(r"<([a-z]+)\b", before_header(html)) == ["a", "div"]
    assert "</footer><p " in html and "Design preview" in html.split("</footer>")[1]


@pytest.mark.django_db
def test_build_pages_shop_note_and_page_links(client):
    """On Pages only: a note above the filters, and ?page=N links to built page/N/ folders.
    The Django page never has the note."""
    script = load_script("build_pages")
    html = client.get("/shop/").content.decode()
    assert "Filters work on the full site." not in html
    built = script.finish(html, "/QNC-ECOM-WEB/", "/shop/")
    assert built.count('<p class="filters__note">Filters work on the full site.</p>') == 1
    assert built.index("filters__note") < built.index('<div class="filters__body">')
    assert 'href="/QNC-ECOM-WEB/shop/page/2/"' in built
    assert 'href="?page=' not in built
    assert "/shop/page/2/" in set(script.internal_links(html, "/shop/"))
    # From page 2, page 1 is the listing itself.
    page_two = client.get("/shop/?page=2").content.decode()
    assert 'href="/QNC-ECOM-WEB/shop/"' in script.finish(
        page_two, "/QNC-ECOM-WEB/", "/shop/page/2/"
    )
    # Other pages keep their ?page= links (/ui/ has a sample pagination).
    assert script.page_path("/shop/sofas/page/3/", "1") == "/shop/sofas/"
    assert not [p for p in script.internal_links('<a href="?page=2">', "/ui/") if "page" in p]


@pytest.mark.django_db
def test_build_pages_search_page(preview):
    script = load_script("build_pages")
    assert script.SEARCH in script.START
    html = preview("/shop/search/")
    assert html.count("Search does not work in this preview.") == 1
    assert 'class="search-box' not in html
    assert '<a class="chip" href="/QNC-ECOM-WEB/shop/steel/">Steel furniture</a>' in html
    assert 'content="noindex, nofollow"' in html
    # The header's box goes to this page.
    assert 'action="/QNC-ECOM-WEB/shop/search/"' in html
    assert "Search does not work" not in preview("/shop/")


INTERIORS = [
    "/home-interior/",
    "/home-interior/kitchen/",
    "/home-interior/bedroom/",
    "/home-interior/dining/",
    "/home-interior/living-room/",
]
BASE = "/QNC-ECOM-WEB/"


@pytest.fixture
def preview(client, settings):
    """A page as build_pages writes it."""
    settings.PLANNER_ENABLED = False
    settings.SHOW_SAMPLE_CONTENT = True
    script = load_script("build_pages")

    def page(path):
        response = client.get(path)
        assert response.status_code == 200, path
        return script.finish(response.content.decode(), BASE, path)

    return page


@pytest.mark.django_db
@pytest.mark.parametrize("path", INTERIORS)
def test_build_pages_interiors(preview, path):
    html = preview(path)
    assert html.count('<meta name="robots" content="noindex, nofollow">') == 1
    assert "Opening soon" in html and "/planner/" not in html
    # Every root link has the subfolder, and nothing names this PC.
    roots = re.findall(r'(?:href|src|action|poster)="(/[^"]*)"', html)
    assert roots and all(link.startswith(BASE) for link in roots)
    assert "localhost" not in html and "/accounts/" not in html
    for other in INTERIORS:
        if other != path:
            assert f'href="{BASE.rstrip("/")}{other}"' in html
    assert f'href="{BASE}home-interior/#enquiry"' in html  # the menu's Book a consultation


@pytest.mark.django_db
@pytest.mark.parametrize("path", [*INTERIORS, "/contact/"])
def test_build_pages_enquiry_never_leaves_the_page(preview, path):
    html = preview(path)
    form = re.search(r"<form [^>]*data-enquiry-form>.*?</form>", html, re.S).group(0)
    tag = form[: form.index(">") + 1]
    # A dialog form outside a <dialog> sends nothing, even without JavaScript.
    assert 'method="dialog"' in tag and "action=" not in tag
    assert "csrfmiddlewaretoken" not in form and "formaction" not in form
    # The full site's checks: the same fields and wording, read by the same script.
    for name in ("name", "phone", "consent"):
        assert re.search(rf'data-field="{name}" data-required="[^"]+"', form), name
    assert f'src="{BASE}static/js/interiors.js"' in html
    # The thank-you is already in the page.
    sent = re.search(r"<template data-sent-template>(.*?)</template>", html, re.S).group(1)
    assert "Sample: this enquiry was not sent" in sent and "again=1" not in html
    assert 'href="#enquiry" data-again' in sent


def test_build_pages_enquiry_script_makes_no_requests():
    js = (BASE_DIR / "scripts" / "pages_enquiry.js").read_text(encoding="utf-8")
    assert "event.defaultPrevented) return;" in js and "event.preventDefault();" in js
    for word in ("fetch", "XMLHttpRequest", "sendBeacon", "location", ".submit(", "http"):
        assert word not in js, word


@pytest.mark.django_db
def test_build_pages_has_no_account_links(preview, settings):
    settings.DEBUG = True  # /ui/ is there only in development.
    for path in ("/", "/ui/", "/cart/", "/home-interior/kitchen/"):
        html = preview(path)
        assert not re.search(r'(?:href|action)="[^"]*/accounts?/', html), path
        assert "data-auth-dialog" not in html and "data-auth-open" not in html, path
        assert "ui-account" not in html, path
        assert "site-header__cart" in html, path


@pytest.mark.django_db
def test_build_pages_shows_the_signed_out_account_menu_only(preview, client, settings):
    settings.DEBUG = True
    user = get_user_model().objects.create_user("a@example.com", "x-12345678", first_name="Asha M")
    client.force_login(user)  # as the sample customer's order pages are made
    for path, headers in (("/", 1), ("/ui/", 6)):
        html = preview(path)
        menus = re.findall(r'<div class="account-menu".*?</ul>.*?</div>\s*</div>', html, re.S)
        assert len(menus) == headers, path
        for menu in menus:
            assert 'aria-label="Account"' in menu and "account-menu__dot" not in menu
            assert "Hi, " not in menu and "Log out" not in menu and "Asha" not in menu
            for name in ("Sign in", "Create an account"):
                assert f'role="menuitem" aria-disabled="true">{name}</span>' in menu
            assert f'href="{BASE}track/">Track an order</a>' in menu
            assert "Sign-in does not work in this preview." in menu
        assert len(set(re.findall(r'id="([^"]*-account)"', html))) == headers


@pytest.mark.django_db
def test_home_page_links_to_the_rooms_on_pages(preview):
    html = preview("/")
    for path in INTERIORS:
        assert f'href="{BASE.rstrip("/")}{path}"' in html, path


def test_build_pages_needs_the_planner_off_and_sample_content(tmp_path, settings):
    script = load_script("build_pages")
    for planner, sample in ((True, True), (False, False)):
        settings.PLANNER_ENABLED, settings.SHOW_SAMPLE_CONTENT = planner, sample
        with pytest.raises(SystemExit, match="PLANNER_ENABLED off"):
            script.build(tmp_path / "site", BASE)


def test_build_pages_stops_on_private_or_missing_pages(tmp_path):
    script = load_script("build_pages")
    check, needed = (
        script.check,
        [
            *INTERIORS,
            "/about/",
            "/contact/",
            "/shop/search/",
            *script.POLICIES,
            *script.pages_orders.PAGES,
        ],
    )
    for built, name in (
        (needed[1:], "index.html"),
        ([*needed, "/accounts/login/"], "index.html"),
        ([*needed, "/admin/"], "index.html"),
        (INTERIORS, "index.html"),  # no checkout pages
        ([p for p in needed if p != "/terms/"], "index.html"),
        (needed, ".env"),
    ):
        out = tmp_path / "site"
        out.mkdir()
        (out / name).write_text("x", encoding="utf-8")
        with pytest.raises(SystemExit, match="Stopped"):
            check(out, built)
        assert not out.exists()

    # The phone number and the showroom must be there (lost once, through a blank cached row).
    good = "\n".join(script.HOME_NEEDS)
    for home, stops in (
        (good, False),
        *((good.replace(text, ""), True) for text in script.HOME_NEEDS),
    ):
        out = tmp_path / "home"
        out.mkdir(exist_ok=True)
        (out / "index.html").write_text(home, encoding="utf-8")
        if stops:
            with pytest.raises(SystemExit, match="Not on the home page"):
                check(out, needed)
        else:
            check(out, needed)


@pytest.mark.django_db
def test_build_pages_uses_its_own_sample_shop(client, settings, monkeypatch):
    """Not the local database or cache: here both have a blank row."""
    settings.SHOW_SAMPLE_CONTENT = True
    script = load_script("build_pages")
    assert not any(text in client.get("/").content.decode() for text in script.HOME_NEEDS)
    pages = {}
    monkeypatch.setattr(
        script, "_build", lambda out, base: pages.update(home=client.get("/").content.decode())
    )
    settings.PLANNER_ENABLED = False
    script.build(None, BASE)
    assert all(text in pages["home"] for text in script.HOME_NEEDS)


def test_publish_pages_only_from_a_pushed_clean_develop():
    problem = load_script("publish_pages").problem
    assert problem("develop", "", "a1", "a1") is None
    assert "develop" in problem("feature/x", "", "a1", "a1")
    assert "not committed" in problem("develop", " M README.md", "a1", "a1")
    assert "origin/develop" in problem("develop", "", "a1", "b2")


def test_publish_pages_stamps_every_page(tmp_path, monkeypatch):
    script = load_script("publish_pages")
    stamp = script.new_stamp("a1b2c3")
    assert re.fullmatch(r"a1b2c3 \d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", stamp)
    pages = [tmp_path / name for name in ("index.html", "404.html", "about/index.html")]
    noindex = '<meta name="robots" content="noindex, nofollow">'
    for page in pages:
        page.parent.mkdir(exist_ok=True)
        page.write_text(f"<html><head>\n{noindex}</head></html>", encoding="utf-8")
    (tmp_path / "static").mkdir()
    monkeypatch.setattr(script, "git", lambda *args: "")
    with pytest.raises(SystemExit, match="No build stamp"):
        script.check_files(tmp_path, stamp)
    script.add_stamp(tmp_path, stamp)
    script.check_files(tmp_path, stamp)
    for page in pages:
        assert page.read_text(encoding="utf-8").count(f'<meta name="build" content="{stamp}">') == 1


def test_publish_pages_waits_for_its_own_stamp(monkeypatch):
    """An old stamp, a page without one and an error all mean "not yet"."""
    script = load_script("publish_pages")
    answers = ["a1 old", "", None, "b2 older", "b2 new"]
    waits = []
    monkeypatch.setattr(script, "live_stamp", lambda: answers.pop(0))
    monkeypatch.setattr(script.time, "sleep", waits.append)
    script.wait_until_live("b2 new")
    assert not answers and len(waits) == 4


@pytest.mark.parametrize(
    "found, says", [("a1 old", "a1 old"), ("", "stamp: none"), (None, "could not be read")]
)
def test_publish_pages_times_out_with_a_clear_message(monkeypatch, found, says):
    script = load_script("publish_pages")
    clock = [0]
    monkeypatch.setattr(script, "live_stamp", lambda: found)
    monkeypatch.setattr(
        script,
        "time",
        SimpleNamespace(
            monotonic=lambda: clock[0],
            sleep=lambda seconds: clock.__setitem__(0, clock[0] + seconds),
        ),
    )
    with pytest.raises(SystemExit) as stop:
        script.wait_until_live("b2 new")
    message = str(stop.value)
    assert "Timed out after 5 minutes" in message and "Expected stamp: b2 new" in message
    assert says in message and clock[0] == 300


@pytest.mark.django_db
def test_build_pages_checkout_walk_through(settings):
    """Checkout, payment, order and tracking for the sample customer, with no server."""
    settings.PLANNER_ENABLED = False
    settings.SHOW_SAMPLE_CONTENT = True
    script = load_script("build_pages")
    users, sessions = get_user_model().objects.count(), Session.objects.count()
    pages = script.order_pages(BASE)
    # The sample customer and session are gone again.
    assert (get_user_model().objects.count(), Session.objects.count()) == (users, sessions)
    assert sorted(pages) == sorted(script.pages_orders.PAGES)

    data = {}
    for path, html in pages.items():
        assert '<meta name="robots" content="noindex, nofollow">' in html, path
        assert "/accounts/" not in html and "/account/" not in html, path
        assert "localhost" not in html and "?t=" not in html, path
        roots = re.findall(r'(?:href|src|action)="(/[^"]*)"', html)
        assert roots and all(link.startswith(BASE) for link in roots), path
        # No form can send anything: only the header's search has an address.
        for form in re.findall(r"<form [^>]*>", html):
            assert 'role="search"' in form or ('method="dialog"' in form and "action" not in form)
        found = re.search(r"data-pages-orders>(.*?)</script>", html, re.S)
        if found:
            data[path] = json.loads(found.group(1))
            assert "csrfmiddlewaretoken" not in found.group(1), path

    checkout = data["/checkout/"]
    names = ["contact", "address", "delivery", "billing", "review"]
    answers = checkout["answers"]
    assert [answer["open"] for answer in answers["next"]] == names
    assert [sorted(group) for group in answers["edit"]] == [sorted(names[:n]) for n in range(5)]
    for group in answers["edit"]:
        assert all(answer["open"] == step for step, answer in group.items())
    assert answers["terms"]["ok"] is False and "data-form-errors" in answers["terms"]["steps"]
    assert 'value="682017"' in answers["next"][1]["steps"]
    assert 'value="32" selected' in answers["next"][1]["steps"]
    assert checkout["pay"] == f"{BASE}checkout/pay/"
    # Every place the script goes to is a page that is built.
    pay = data["/checkout/pay/"]
    places = [checkout["pay"], pay["failed"], *pay["placed"].values(), data["/track/"]["notFound"]]
    places += [order["url"] for order in data["/track/"]["tracked"]]
    assert {f"/{place.removeprefix(BASE)}" for place in places} <= set(pages)
    assert len(data["/track/"]["tracked"]) == 4
    assert "Paid by UPI" in pages["/order/sample/upi/"]
    assert "Paid by Netbanking" in pages["/order/sample/netbanking/"]
    assert f'href="{BASE}order/sample/status/"' in pages["/order/sample/upi/"]


@pytest.mark.django_db
def test_build_pages_links_to_checkout_and_tracking(preview):
    html = preview("/cart/")
    assert f'href="{BASE}checkout/"' in html and f'href="{BASE}track/"' in html
    assert "Checkout works on the full site." not in html


def test_build_pages_order_script_makes_no_requests():
    js = (BASE_DIR / "scripts" / "pages_orders.js").read_text(encoding="utf-8")
    for word in ("XMLHttpRequest", "sendBeacon", ".submit(", "http", "Storage"):
        assert word not in js, word
    assert js.count("fetch") == 1 and "window.fetch = function" in js  # replaced, never called
