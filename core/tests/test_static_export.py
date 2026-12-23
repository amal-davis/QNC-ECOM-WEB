"""The space under the fixed header, and the static drafts for GitHub Pages
(scripts/export_static.py and scripts/build_pages.py). No browser: markup and script text."""

import importlib.util
import re
from pathlib import Path

import pytest
from django.conf import settings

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
@pytest.mark.parametrize("path", INTERIORS)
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
    check = load_script("build_pages").check
    for built, name in (
        (INTERIORS[1:], "index.html"),
        ([*INTERIORS, "/accounts/login/"], "index.html"),
        ([*INTERIORS, "/checkout/"], "index.html"),
        (INTERIORS, ".env"),
    ):
        out = tmp_path / "site"
        out.mkdir()
        (out / name).write_text("x", encoding="utf-8")
        with pytest.raises(SystemExit, match="Stopped"):
            check(out, built)
        assert not out.exists()
