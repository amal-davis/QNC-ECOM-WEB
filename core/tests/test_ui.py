"""The shared design (S1): placeholder pages, header, footer, components and /ui/."""

import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

import pytest
from django.conf import settings as django_settings
from django.template import RequestContext, Template
from django.urls import resolve, reverse

from catalog.sample import CATEGORIES
from core.models import SiteSettings
from core.tests.test_planner_gate import run_probe

PLACEHOLDER_TEXT = "This page is being prepared."

# Every placeholder page linked from the header and footer (PRD section 4), with its URL.
# The shop listing pages (/shop/ and /shop/<category>/) are real pages: test_shop.py.
LINKED_PAGES = {
    "catalog:search": "/shop/search/",
    "catalog:offers": "/offers/",
    "content:home_interior": "/home-interior/",
    "content:about": "/about/",
    "content:careers": "/careers/",
    "content:contact": "/contact/",
    "content:privacy_policy": "/privacy-policy/",
    "content:terms": "/terms/",
    "content:refund_policy": "/refund-policy/",
    "content:shipping_policy": "/shipping-policy/",
    "accounts:login": "/accounts/login/",
    "accounts:account": "/account/",
    "orders:checkout": "/checkout/",
    "orders:track": "/track/",
}


class Collector(HTMLParser):
    """Collects ids, links and the elements that menu and search buttons control."""

    def __init__(self):
        super().__init__()
        self.ids = []
        self.hrefs = []
        self.drawer_buttons = []
        self.search_buttons = []
        self.dialogs = []
        self.forms = []
        self.labelled_by = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "a" and "href" in attrs:
            self.hrefs.append(attrs["href"])
        if "data-drawer-open" in attrs:
            self.drawer_buttons.append(attrs["aria-controls"])
        if "data-search-toggle" in attrs:
            self.search_buttons.append(attrs["aria-controls"])
        if tag == "dialog":
            self.dialogs.append(attrs.get("id"))
        if tag == "form":
            self.forms.append(attrs.get("id"))
        for name in ("aria-labelledby", "aria-describedby", "aria-controls", "for"):
            if name in attrs:
                self.labelled_by.extend(attrs[name].split())


def parse(html):
    collector = Collector()
    collector.feed(html)
    return collector


def fill_settings(**values):
    row = SiteSettings.load()
    for name, value in values.items():
        setattr(row, name, value)
    row.save()


# ---------- URL names and the placeholder page ----------


@pytest.mark.parametrize("name, path", LINKED_PAGES.items())
def test_url_names_match_the_prd(name, path):
    assert reverse(name) == path


# Linked pages that are built: the account pages (core/tests/test_account_pages.py). /account/
# asks for a log in first, then shows its placeholder with Log out.
BUILT = {
    "/accounts/login/", "/account/", "/checkout/", "/track/", "/home-interior/", "/contact/",
    "/about/", "/shop/search/", "/privacy-policy/", "/terms/", "/refund-policy/",
    "/shipping-policy/",
}  # fmt: skip


@pytest.mark.django_db
@pytest.mark.parametrize("path", [p for p in LINKED_PAGES.values() if p not in BUILT])
def test_linked_pages_show_the_placeholder(client, path):
    response = client.get(path)
    assert response.status_code == 200
    html = response.content.decode()
    assert PLACEHOLDER_TEXT in html
    assert '<meta name="robots" content="noindex">' in html
    assert "pages/coming_soon.html" in [t.name for t in response.templates]


@pytest.mark.django_db
@pytest.mark.parametrize("slug", ["steel", "wooden", "kids", "accessories", "sofas"])
def test_shop_categories(client, slug):
    assert reverse("catalog:category", args=[slug]) == f"/shop/{slug}/"
    response = client.get(f"/shop/{slug}/")
    assert response.status_code == 200
    assert f"<h1>{CATEGORIES[slug][0]}</h1>" in response.content.decode()


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/shop/chairs/", "/shop/p/", "/offers/a/b/"])
def test_other_shop_slugs_are_404(client, path):
    assert client.get(path).status_code == 404


def test_search_is_never_a_category():
    assert resolve("/shop/search/").url_name == "search"
    assert "search" not in CATEGORIES
    assert "p" not in CATEGORIES


def test_no_store_url_uses_the_planner_prefixes():
    for path in LINKED_PAGES.values():
        assert not path.startswith(("/planner/", "/api/planner/"))


# ---------- Header and footer ----------


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/", "/about/", "/no-such-page/"])
def test_every_internal_link_works(client, path):
    html = client.get(path).content.decode()
    links = {h.split("?")[0].split("#")[0] for h in parse(html).hrefs if h.startswith("/")}
    assert links, "no internal links found"
    for link in links:
        if link.startswith("/static/"):
            continue
        assert client.get(link).status_code == 200, link


@pytest.mark.django_db
def test_header_links(client):
    html = client.get("/").content.decode()
    nav = html[
        html.index('<nav class="site-nav"') : html.index(
            "</nav>", html.index('<nav class="site-nav"')
        )
    ]
    for label in [
        "Steel furniture",
        "Wooden furniture",
        "Sofas",
        "Kids",
        "Accessories",
        "Home interior",
    ]:
        assert f'<span class="nav-full">{label}</span>' in nav, label
    # "Shop all" left the top row; it is inside the panels and on the home page.
    assert '<span class="nav-full">Shop all' not in nav
    for label in ["Log in", "Cart"]:
        assert f"{label}</span>" in html, label
    assert 'action="/shop/search/"' in html
    assert 'name="q"' in html
    # Signed out, the drawer's "My account" tile goes to the Log in page.
    assert '<a href="/accounts/login/" aria-haspopup="dialog" data-auth-open><svg' in html
    assert 'href="/account/"' not in html


@pytest.mark.django_db
def test_header_shows_my_account_when_signed_in(client, django_user_model):
    user = django_user_model.objects.create_user(email="a@example.com", password="x-12345678")
    client.force_login(user)
    html = client.get("/").content.decode()
    assert "My account" in html
    assert 'href="/account/"' in html
    assert ">Log in<" not in html


@pytest.mark.django_db
def test_current_page_is_marked_in_the_menu(client):
    html = client.get("/shop/sofas/").content.decode()
    assert (
        '<a class="site-nav__link" href="/shop/sofas/" aria-current="page"><span class="nav-full">'
        "Sofas</span>"
    ) in html


PAGES_TO_SCAN = [
    "/",
    *LINKED_PAGES.values(),
    "/shop/",
    "/shop/sofas/",
    "/shop/p/three-seater-fabric-sofa-grey/",
    "/offers/steel-almirahs/",
    "/no-such-page/",
]


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/", "/about/", "/no-such-page/"])
def test_3d_link_with_the_planner_off_goes_to_the_home_section(client, settings, path):
    settings.PLANNER_ENABLED = False
    html = client.get(path).content.decode()
    header = html[: html.index("</header>")]
    # The menu row, the Home interior panel, the drawer tile and the drawer accordion.
    assert header.count('<a class="planner-link" href="/#design-3d">') == 1
    assert header.count('href="/#design-3d"') == 4
    assert '<span class="nav-full">Plan your space in 3D</span>' in header
    assert "/planner/" not in html


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/", "/about/"])
def test_3d_link_with_the_planner_on_goes_to_the_planner(client, settings, path):
    # Only the setting changes; the planner app itself is not loaded here.
    settings.PLANNER_ENABLED = True
    html = client.get(path).content.decode()
    header = html[: html.index("</header>")]
    assert header.count('<a class="planner-link" href="/planner/">') == 1
    assert header.count('href="/planner/"') == 4
    assert "#design-3d" not in html.split("<main")[0]


@pytest.mark.django_db
def test_with_the_planner_off_no_page_links_to_the_planner(client, settings):
    settings.PLANNER_ENABLED = False
    for path in PAGES_TO_SCAN:
        hrefs = parse(client.get(path).content.decode()).hrefs
        assert not [h for h in hrefs if "/planner" in h], path
    # And its URLs are not there. They are fixed when Django starts, so this needs a process
    # started with the planner off.
    probe = run_probe(False)
    for key in ["page", "page_with_room", "page_under_api_prefix"]:
        assert probe[key] == 404, key


def test_drawer_closes_before_going_to_a_part_of_the_page(settings):
    """site.js: a drawer link to the current page's #section closes the drawer first."""
    from pathlib import Path

    js = Path(settings.BASE_DIR, "static", "js", "site.js").read_text()
    assert "link.pathname !== window.location.pathname" in js
    assert "pendingHash = link.hash;" in js
    assert js.index("closeDrawer(dialog);", js.index("pendingHash = link.hash;")) > 0


def test_planner_cta_is_decided_in_one_place(settings):
    from core.planner_cta import planner_cta

    settings.PLANNER_ENABLED = False
    assert planner_cta() == {
        "enabled": False,
        "nav_url": "/#design-3d",
        "label": "Opening soon",
        "button_label": "Plan your room with us",
        "button_url": "/contact/",
        "note": "Until the planner opens, send us your room size and we will plan it with you.",
        "product_label": "",
        "product_url": "",
    }
    settings.PLANNER_ENABLED = True
    assert planner_cta() == {
        "enabled": True,
        "nav_url": "/planner/",
        "label": "",
        "button_label": "Start designing",
        "button_url": "/planner/",
        "note": "",
        "product_label": "Plan this in your room",
        "product_url": "/planner/",
    }


@pytest.mark.django_db
def test_footer_links_and_blank_details_hidden(client):
    html = client.get("/").content.decode()
    footer = html[html.index('<footer class="site-footer">') :]
    for slug in CATEGORIES:
        assert f'href="/shop/{slug}/"' in footer
    for path in [
        "/home-interior/",
        "/about/",
        "/careers/",
        "/contact/",
        "/privacy-policy/",
        "/terms/",
        "/refund-policy/",
        "/shipping-policy/",
    ]:
        assert f'href="{path}"' in footer
    assert "qnc-logo-full" in footer
    # The design's footer wording.
    for label in ["Kids", "About", "Contact", "Shipping", "Refunds", "Privacy", "Terms"]:
        assert f">{label}</a>" in footer, label
    assert "Offers" not in footer  # its page is not built yet (S2)
    for hidden in [
        'id="footer-contact"',
        "tel:",
        "mailto:",
        "wa.me",
        "whatsapp-button",
        'target="_blank"',
    ]:
        assert hidden not in html
    # The social icons always show; blank ones are not links (core/tests/test_footer.py).
    assert "Facebook (link coming soon)" in footer


@pytest.mark.django_db
def test_footer_and_whatsapp_button_show_filled_details(client, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        fill_settings(
            phone="+914840000000",
            whatsapp_number="+91 94000 00000",
            email="shop@example.com",
            youtube_url="https://youtube.com/test",
            address_line1="1 Main Road",
            city="Kochi",
            pincode="682001",
            gstin="32AAAAA0000A1ZB",
        )
    html = client.get("/").content.decode()
    footer = html[html.index('<footer class="site-footer">') :]
    assert "Contact us" in footer
    assert "1 Main Road" in footer and 'GSTIN: <span class="code">32AAAAA0000A1ZB</span>' in footer
    assert 'href="tel:+914840000000"' in html
    assert 'href="mailto:shop@example.com"' in html
    assert "QNC Interior on YouTube (opens in a new tab)" in footer
    assert "Instagram (link coming soon)" in footer
    assert '<a class="whatsapp-button" href="https://wa.me/919400000000"' in html


# ---------- Templates ----------


@pytest.mark.django_db
def test_fullscreen_template_has_slim_header_and_no_footer(rf):
    source = (
        "{% extends 'base_fullscreen.html' %}"
        "{% block title %}[title]{% endblock %}{% block meta %}[meta]{% endblock %}"
        "{% block extra_head %}[extra_head]{% endblock %}{% block content %}[content]{% endblock %}"
        "{% block extra_scripts %}[extra_scripts]{% endblock %}"
    )
    request = rf.get("/")
    from django.contrib.auth.models import AnonymousUser

    request.user = AnonymousUser()
    html = Template(source).render(RequestContext(request))
    assert '<header class="site-header site-header--slim">' in html
    assert "<footer" not in html
    assert "<dialog" not in html
    assert "whatsapp-button" not in html
    assert 'class="fullscreen"' in html


@pytest.mark.django_db
def test_base_loads_the_design_files(client):
    html = client.get("/").content.decode()
    for path in [
        "/static/css/tokens.css",
        "/static/css/base.css",
        "/static/css/components.css",
        "/static/js/site.js",
        "/static/fonts/archivo/archivo-latin-wdth-normal.woff2",
        "/static/images/brand/favicon-32.png",
        "/static/images/brand/favicon-180.png",
        "/static/images/brand/qnc-logo-header.png",
    ]:
        assert f'"{path}"' in html, path
    assert "fonts.googleapis" not in html


def test_no_external_font_or_script_in_static_files(settings):
    import re
    from pathlib import Path

    for path in Path(settings.BASE_DIR, "static").rglob("*.*"):
        if path.suffix == ".css":
            text = path.read_text()
            # The SVG namespace inside a data: URL is not a request.
            assert not re.search(r"url\(\s*[\"']?(https?:)?//", text), path
            assert "@import" not in text, path
        if path.suffix == ".js":
            assert not re.search(r"https?://", path.read_text()), path


# ---------- /ui/ preview ----------


@pytest.mark.django_db
def test_ui_preview_is_404_when_debug_is_false(client, settings):
    settings.DEBUG = False
    assert client.get("/ui/").status_code == 404


@pytest.mark.django_db
def test_ui_preview_works_when_debug_is_true(client, settings):
    settings.DEBUG = True
    response = client.get("/ui/")
    assert response.status_code == 200
    html = response.content.decode()
    for text in [
        "Plan your space in 3D",
        "Opening soon",
        "Plan your room with us",
        "Start designing",
        "Three-door steel wardrobe with full-length mirror",
        "Made to order, 21 days",
        "Made to order, 1 day",
        "15% off",
        "Out of stock",
        "In stock",
        "16% off",
        "₹1,499.50",
        "This field is required.",
        "Page 7 of 20",
        "Product photo",
        "Images and picture tiles",
        "/static/images/sample/p_sofa3-400.jpg 400w",
        "Chat on WhatsApp",
        "Added to your cart.",
    ]:
        assert text in html, text


@pytest.mark.django_db
def test_ui_preview_has_no_planner_link(client, settings):
    settings.DEBUG = True
    settings.PLANNER_ENABLED = False
    hrefs = parse(client.get("/ui/").content.decode()).hrefs
    assert not [h for h in hrefs if "/planner" in h]


@pytest.mark.django_db
def test_ui_preview_ids_are_unique_and_each_button_has_its_own_target(client, settings):
    settings.DEBUG = True
    page = parse(client.get("/ui/").content.decode())

    repeated = [name for name, count in Counter(page.ids).items() if count > 1]
    assert repeated == []

    # Five full headers: the page's own and four samples. Each menu button opens its own drawer.
    assert len(page.drawer_buttons) == 5
    assert len(set(page.drawer_buttons)) == 5
    # The other dialogs: the product page's picture viewer and the log in pop-up (opened by
    # the Log in links, not a menu button).
    others = {"viewer", "auth-dialog"}
    assert sorted(page.drawer_buttons) == sorted(d for d in page.dialogs if d not in others)
    assert "viewer" in page.dialogs and "auth-dialog" in page.dialogs
    assert len(set(page.search_buttons)) == 5
    assert set(page.search_buttons) <= set(page.forms)

    # Every id that a label, aria-* attribute or button points to exists.
    assert set(page.labelled_by) <= set(page.ids)


@pytest.mark.django_db
def test_ordinary_page_ids_are_unique(client):
    page = parse(client.get("/").content.decode())
    assert [n for n, c in Counter(page.ids).items() if c > 1] == []
    assert set(page.labelled_by) <= set(page.ids)


# ---------- Words never break in the middle (docs/DESIGN.md section 12) ----------


def test_only_long_codes_may_break_inside_a_word():
    allowed = {".code", ".cart-line__sku", ".coupon__code", ".co-number"}
    breaking = (
        r"(overflow-wrap|word-wrap):\s*(anywhere|break-word)|word-break:\s*break-|hyphens:\s*auto"
    )
    found = set()
    for path in (Path(django_settings.BASE_DIR) / "static" / "css").glob("*.css"):
        css = re.sub(r"/\*.*?\*/", "", path.read_text("utf-8"), flags=re.S)
        for selector, rule in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
            if re.search(breaking, rule):
                found.add(selector.strip())
    assert found == allowed
    for path in (Path(django_settings.BASE_DIR) / "templates").rglob("*.html"):
        assert not re.search(breaking, path.read_text("utf-8")), path


def test_headings_and_display_text_keep_words_whole():
    css = (Path(django_settings.BASE_DIR) / "static" / "css" / "base.css").read_text("utf-8")
    selectors, rule = re.search(r"\n(h1, h2, h3, h4, legend[^{]*)\{([^}]*)\}", css).groups()
    names = {name.strip() for name in selectors.split(",")}
    assert {"h1", "h2", "h3", "button", ".btn", "nav a", ".tile", ".product-card__name"} <= names
    for line in ("overflow-wrap: normal;", "word-break: normal;", "hyphens: manual;"):
        assert line in rule
