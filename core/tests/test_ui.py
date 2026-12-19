"""The shared design (S1): placeholder pages, header, footer, components and /ui/."""

from collections import Counter
from html.parser import HTMLParser

import pytest
from django.template import RequestContext, Template
from django.urls import resolve, reverse

from catalog.views import SHOP_CATEGORIES
from core.models import SiteSettings

PLACEHOLDER_TEXT = "This page is being prepared."

# Every page linked from the header and footer (PRD section 4), with its URL.
LINKED_PAGES = {
    "catalog:steel_furniture": "/steel-furniture/",
    "catalog:wooden_furniture": "/wooden-furniture/",
    "catalog:sofas": "/sofas/",
    "catalog:shop": "/shop/",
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
    "cart:cart": "/cart/",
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


@pytest.mark.django_db
@pytest.mark.parametrize("path", LINKED_PAGES.values())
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
    assert SHOP_CATEGORIES[slug] in response.content.decode()


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/shop/chairs/", "/shop/p/", "/shop/p/some-product/"])
def test_other_shop_slugs_are_404(client, path):
    assert client.get(path).status_code == 404


def test_search_is_never_a_category():
    assert resolve("/shop/search/").url_name == "search"
    assert "search" not in SHOP_CATEGORIES
    assert "p" not in SHOP_CATEGORIES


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
    for label in [
        "Steel furniture",
        "Wooden furniture",
        "Sofas",
        "Home interior",
        "Shop all",
        "Offers",
        "Log in",
        "Cart",
    ]:
        assert f">{label}<" in html or f"{label}</span>" in html, label
    assert 'action="/shop/search/"' in html
    assert 'name="q"' in html
    assert "My account" not in html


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
    html = client.get("/sofas/").content.decode()
    assert '<a href="/sofas/" aria-current="page">Sofas</a>' in html


@pytest.mark.django_db
def test_3d_link_hidden_when_planner_disabled(client, settings):
    settings.PLANNER_ENABLED = False
    html = client.get("/").content.decode()
    assert "Design your space in 3D" not in html
    assert "/planner/" not in html


@pytest.mark.django_db
def test_3d_link_shown_when_planner_enabled(client, settings):
    # Only the context processor's flag changes; the planner app itself is not loaded here.
    settings.PLANNER_ENABLED = True
    html = client.get("/").content.decode()
    assert html.count('<a class="planner-link" href="/planner/">') == 2  # Menu row and drawer.
    assert "Design your space in 3D" in html


@pytest.mark.django_db
def test_footer_links_and_blank_details_hidden(client):
    html = client.get("/").content.decode()
    footer = html[html.index('<footer class="site-footer">') :]
    for slug in SHOP_CATEGORIES:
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
    for hidden in ["Get in touch", "tel:", "mailto:", "wa.me", "Facebook", "whatsapp-button"]:
        assert hidden not in html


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
        )
    html = client.get("/").content.decode()
    assert "Get in touch" in html
    assert 'href="tel:+914840000000"' in html
    assert 'href="mailto:shop@example.com"' in html
    assert ">YouTube<" in html
    assert "Instagram" not in html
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
        "Design your space in 3D",
        "Three-door steel wardrobe with full-length mirror",
        "Made to order, ready in 21 days",
        "Made to order, ready in 1 day",
        "Out of stock",
        "In stock",
        "Save ₹25,000",
        "₹1,499.50",
        "This field is required.",
        "Page 7 of 20",
        "Product photo",
        "Category photo",
        "Chat on WhatsApp",
        "Added to your cart.",
    ]:
        assert text in html, text


@pytest.mark.django_db
def test_ui_preview_ids_are_unique_and_each_button_has_its_own_target(client, settings):
    settings.DEBUG = True
    page = parse(client.get("/ui/").content.decode())

    repeated = [name for name, count in Counter(page.ids).items() if count > 1]
    assert repeated == []

    # Four full headers: the page's own and three samples. Each menu button opens its own drawer.
    assert len(page.drawer_buttons) == 4
    assert len(set(page.drawer_buttons)) == 4
    assert sorted(page.drawer_buttons) == sorted(page.dialogs)
    assert len(set(page.search_buttons)) == 4
    assert set(page.search_buttons) <= set(page.forms)

    # Every id that a label, aria-* attribute or button points to exists.
    assert set(page.labelled_by) <= set(page.ids)


@pytest.mark.django_db
def test_ordinary_page_ids_are_unique(client):
    page = parse(client.get("/").content.decode())
    assert [n for n, c in Counter(page.ids).items() if c > 1] == []
    assert set(page.labelled_by) <= set(page.ids)
