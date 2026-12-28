"""The rebuilt footer (S1, 21 December 2026): columns, contact lines from SiteSettings, blank
details hidden, social icons, links, tap areas and contrast."""

import datetime
import re
from pathlib import Path

import pytest
from django.conf import settings as django_settings

from core.models import SiteSettings
from core.tests.test_contrast import NON_TEXT, TEXT, contrast, read_colours
from core.tests.test_ui import fill_settings, parse

STATIC = Path(django_settings.BASE_DIR) / "static"
TEMPLATES = Path(django_settings.BASE_DIR) / "templates"

FULL = {
    "business_name": "QNC Interior",
    "address_line1": "12/345 MG Road",
    "address_line2": "Near Town Hall",
    "city": "Kochi",
    "district": "Ernakulam",
    "pincode": "682011",
    "phone": "+91 98470 12345",
    "email": "shop@example.com",
    "whatsapp_number": "+91 94000 00000",
    "opening_hours": "Monday to Saturday, 9:30 am to 8 pm",
    "facebook_url": "https://example.com/fb",
    "instagram_url": "https://example.com/ig",
    "youtube_url": "https://example.com/yt",
    "gstin": "32AAAAA0000A1ZB",
}

# Field: text that only its contact line renders.
CONTACT_LINES = {
    "address": '<span class="visually-hidden">Address: </span>',
    "phone": 'href="tel:+919847012345"',
    "email": 'href="mailto:shop@example.com"',
    "whatsapp_number": '<span class="visually-hidden">WhatsApp: </span>+91 94000 00000</a>',
    "opening_hours": "Opening hours: </span>Monday to Saturday, 9:30 am to 8 pm",
}
ADDRESS_FIELDS = ("address_line1", "address_line2", "city", "district", "pincode")


@pytest.fixture
def fill(django_capture_on_commit_callbacks):
    def apply(**values):
        with django_capture_on_commit_callbacks(execute=True):
            fill_settings(**values)

    return apply


def footer_of(client, path="/"):
    response = client.get(path)
    assert response.status_code == 200
    html = response.content.decode()
    return html[html.index('<footer class="site-footer">') : html.index("</footer>")]


def blank(*fields):
    values = dict(FULL)
    for field in fields:
        values[field] = ""
    return values


# ---------- Columns and contact lines ----------


@pytest.mark.django_db
def test_full_footer(client, fill):
    fill(**FULL)
    footer = footer_of(client)
    assert "Furniture and home interiors, Kerala" in footer
    assert '<h2 class="site-footer__heading" id="footer-contact">Contact us</h2>' in footer
    assert "12/345 MG Road, Near Town Hall<br>Kochi, Ernakulam, Kerala 682011" in footer
    for marker in CONTACT_LINES.values():
        assert marker in footer, marker
    assert 'href="https://wa.me/919400000000" rel="noopener">' in footer
    assert "site-footer__grid--no-contact" not in footer
    year = datetime.date.today().year
    assert f"<p>&copy; {year} QNC Interior</p>" in footer
    assert '<p>GSTIN: <span class="code">32AAAAA0000A1ZB</span></p>' in footer


@pytest.mark.django_db
def test_each_contact_line_has_an_amber_icon(client, fill):
    fill(**FULL)
    footer = footer_of(client)
    contact = footer[footer.index('id="footer-contact"') :]
    assert contact.count("<li><svg") == 5
    css = (STATIC / "css" / "base.css").read_text()
    assert re.search(r"\.site-footer__contact svg \{[^}]*color: var\(--color-amber\)", css)


@pytest.mark.django_db
@pytest.mark.parametrize("line", CONTACT_LINES)
def test_each_contact_line_is_hidden_when_blank(client, fill, line):
    fields = ADDRESS_FIELDS if line == "address" else (line,)
    fill(**blank(*fields))
    footer = footer_of(client)
    assert CONTACT_LINES[line] not in footer
    for other, marker in CONTACT_LINES.items():
        if other != line:
            assert marker in footer, other


@pytest.mark.django_db
def test_without_contact_details_the_column_goes(client, fill):
    fill(**blank(*ADDRESS_FIELDS, "phone", "email", "whatsapp_number", "opening_hours"))
    footer = footer_of(client)
    assert "Contact us" not in footer
    assert 'class="site-footer__grid site-footer__grid--no-contact"' in footer
    css = (STATIC / "css" / "base.css").read_text()
    assert 'grid-template-areas: "brand shop company";' in css


@pytest.mark.django_db
def test_gstin_hidden_when_blank(client, fill):
    fill(**blank("gstin"))
    assert "GSTIN" not in footer_of(client)


@pytest.mark.django_db
def test_copyright_uses_the_business_name(client, fill):
    fill(**{**FULL, "legal_name": "QNC Interior Private Limited"})
    assert f"&copy; {datetime.date.today().year} QNC Interior</p>" in footer_of(client)


@pytest.mark.django_db
def test_old_contact_block_under_the_logo_is_gone(client, fill):
    fill(**FULL)
    footer = footer_of(client)
    brand = footer[footer.index("site-footer__brand") : footer.index("site-footer__group--shop")]
    for detail in ("tel:", "mailto:", "MG Road", "Monday"):
        assert detail not in brand
    # Each detail shows once.
    assert footer.count("tel:+919847012345") == 1
    assert footer.count("shop@example.com") == 2  # The mailto: link and its text.


# ---------- Social icons ----------


@pytest.mark.django_db
def test_social_icons_in_order_with_labels_and_new_tab(client, fill):
    fill(**FULL)
    footer = footer_of(client)
    social = footer[footer.index('aria-label="Social media"') :]
    social = social[: social.index("</ul>")]
    links = re.findall(
        r'<a class="social-icon" href="([^"]+)" target="_blank" rel="noopener">', social
    )
    assert links == [
        "https://example.com/fb",
        "https://example.com/ig",
        "https://example.com/yt",
        "https://wa.me/919400000000",
    ]
    labels = re.findall(r'<span class="visually-hidden">([^<]+)</span>', social)
    assert labels == [
        "QNC Interior on Facebook (opens in a new tab)",
        "QNC Interior on Instagram (opens in a new tab)",
        "QNC Interior on YouTube (opens in a new tab)",
        "QNC Interior on WhatsApp (opens in a new tab)",
    ]


@pytest.mark.django_db
def test_blank_social_icons_still_show_but_are_not_links(client, fill):
    fill(**blank("facebook_url", "youtube_url", "whatsapp_number"))
    footer = footer_of(client)
    social = footer[footer.index('aria-label="Social media"') :]
    social = social[: social.index("</ul>")]
    assert social.count("<li>") == 4
    assert social.count('<a class="social-icon"') == 1
    assert social.count('<span class="social-icon social-icon--off">') == 3
    for label in ("Facebook", "YouTube", "WhatsApp"):
        assert f"{label} (link coming soon)" in social
    assert "QNC Interior on Instagram (opens in a new tab)" in social


@pytest.mark.django_db
def test_every_new_tab_link_has_noopener(client, fill):
    fill(**FULL)
    footer = footer_of(client)
    tags = re.findall(r"<a [^>]*>", footer)
    new_tab = [tag for tag in tags if 'target="_blank"' in tag]
    assert len(new_tab) == 4
    assert all('rel="noopener"' in tag for tag in new_tab)


def test_brand_icons_are_inline_and_one_colour():
    icons = (TEMPLATES / "includes" / "icon.html").read_text()
    for name in ("facebook", "instagram", "youtube", "whatsapp"):
        assert f'name == "{name}" %}}<path d="' in icons, name
    assert "Simple" in icons and "CC0" in icons
    svg = icons.split("{% endcomment %}", 1)[1]
    assert "http" not in svg and "<image" not in svg and "<use" not in svg
    assert 'fill="currentColor"' in svg


def test_social_icon_style():
    css = re.sub(r"\s+", " ", (STATIC / "css" / "base.css").read_text())
    rule = re.search(r"\.social-icon \{([^}]*)\}", css).group(1)
    for part in (
        "width: var(--tap-size);",
        "height: var(--tap-size);",
        "border: 1.5px solid var(--color-white);",
        "border-radius: 50%;",
        "color: var(--color-white);",
    ):
        assert part in rule, part
    assert (
        ".site-footer a.social-icon:hover, .site-footer a.social-icon:focus-visible { "
        "border-color: var(--color-amber); background: var(--color-amber); "
        "color: var(--color-navy);"
    ) in css
    # 24 px under the short line and 14 px between icons; not undone by ".site-footer ul".
    assert (
        ".site-footer .site-footer__social { display: flex; flex-wrap: wrap; gap: 0.875rem; "
        "margin-top: var(--space-5); }"
    ) in css
    # Blank icons are not links, so they get no hover.
    assert "social-icon--off:hover" not in css


# ---------- Links ----------


@pytest.mark.django_db
def test_every_footer_link_works(client, fill):
    fill(**FULL)
    footer = footer_of(client)
    hrefs = set(re.findall(r'href="([^"]+)"', footer))
    internal = sorted(h for h in hrefs if h.startswith("/"))
    assert len(internal) >= 15
    for href in internal:
        path = href.split("#", 1)[0]
        assert client.get(path).status_code == 200, href


@pytest.mark.django_db
def test_footer_links(client):
    footer = footer_of(client)
    for label, href in [
        ("Steel furniture", "/shop/steel/"),
        ("Wooden furniture", "/shop/wooden/"),
        ("Sofas", "/shop/sofas/"),
        ("Kids", "/shop/kids/"),
        ("Accessories", "/shop/accessories/"),
        ("Offers", "/offers/"),
        ("About", "/about/"),
        ("Home interior", "/home-interior/"),
        ("Careers", "/careers/"),
        ("Contact", "/contact/"),
        ("Privacy", "/privacy-policy/"),
        ("Terms", "/terms/"),
        ("Refunds", "/refund-policy/"),
        ("Shipping", "/shipping-policy/"),
    ]:
        assert f'<a href="{href}">{label}</a>' in footer, label
    # Policies in the bottom bar, in this order.
    base = footer[footer.index("site-footer__base") :]
    order = [base.index(f">{label}</a>") for label in ("Privacy", "Terms", "Refunds", "Shipping")]
    assert order == sorted(order)


@pytest.mark.django_db
def test_3d_link_follows_the_header_rule(client, settings):
    settings.PLANNER_ENABLED = False
    footer = footer_of(client, "/about/")
    assert '<a href="/#design-3d">Plan your space in 3D</a>' in footer
    assert "/planner" not in footer
    settings.PLANNER_ENABLED = True
    assert '<a href="/planner/">Plan your space in 3D</a>' in footer_of(client, "/about/")


@pytest.mark.django_db
def test_no_planner_link_while_off_with_everything_filled(client, fill, settings):
    settings.PLANNER_ENABLED = False
    fill(**FULL)
    for path in ("/", "/about/", "/contact/"):
        assert "/planner" not in footer_of(client, path), path


@pytest.mark.django_db
def test_ids_unique_and_labels_point_to_them(client, fill):
    fill(**FULL)
    page = parse(client.get("/").content.decode())
    assert len(page.ids) == len(set(page.ids))
    assert set(page.labelled_by) <= set(page.ids)


@pytest.mark.django_db
def test_ui_preview_shows_full_almost_empty_and_empty_footers(client, settings):
    settings.DEBUG = True
    html = client.get("/ui/").content.decode()
    for fid in ("ui-footer-filled", "ui-footer-almost", "ui-footer-empty"):
        assert f'id="{fid}-shop"' in html
    almost = html[
        html.index('id="ui-footer-almost-shop"') : html.index('id="ui-footer-empty-shop"')
    ]
    assert "Contact us" in almost and 'href="tel:+910000000000"' in almost
    assert "mailto:" not in almost and "GSTIN" not in almost
    assert 'id="ui-footer-empty-contact"' not in html


# ---------- Phones, tap areas and contrast ----------


def test_phone_order_and_tap_areas():
    css = re.sub(r"\s+", " ", (STATIC / "css" / "base.css").read_text())
    assert 'grid-template-areas: "brand brand" "contact contact" "shop company";' in css
    assert 'grid-template-areas: "brand shop company contact";' in css
    # Policy links first on phones, after the copyright from 901 px.
    # Policy links: at the right, on one line; they wrap only with large text.
    assert ".site-footer__policies { order: -1; margin-left: auto; }" in css
    assert ".site-footer__policies { order: 0; }" in css
    assert (
        ".site-footer__policies ul { display: flex; flex-wrap: wrap; justify-content: flex-end;"
    ) in css
    for selector in (".site-footer__group a", ".site-footer__policies a"):
        rule = re.search(re.escape(selector) + r" \{([^}]*)\}", css).group(1)
        assert "min-height: var(--tap-size);" in rule, selector
    assert "--tap-size: 2.75rem;" in (STATIC / "css" / "tokens.css").read_text()
    # Long emails wrap instead of making the page scroll sideways at 360 px.
    assert ".code { overflow-wrap: anywhere; }" in css
    footer = (TEMPLATES / "includes" / "footer.html").read_text("utf-8")
    assert '<a class="code" href="mailto:' in footer
    assert ".site-footer__grid > * { min-width: 0; }" in css


@pytest.mark.parametrize(
    "foreground, background, minimum, used_for",
    [
        ("white", "navy", TEXT, "headings; social icon and its outline"),
        ("navy-link", "navy", TEXT, "links, tagline and contact details"),
        ("navy-small", "navy", TEXT, "copyright, GSTIN and policy links (14 px)"),
        ("amber", "navy", NON_TEXT, "contact icons and the social icon hover fill"),
        ("navy", "amber", NON_TEXT, "social icon on its amber hover fill"),
    ],
)
def test_contrast_on_navy(foreground, background, minimum, used_for):
    colours = read_colours()
    ratio = contrast(colours[foreground], colours[background])
    assert ratio >= minimum, f"{foreground} on {background} ({used_for}): {ratio:.2f}:1"


def test_social_links_helper():
    row = SiteSettings(instagram_url="https://example.com/ig", whatsapp_number="+91 90000 00000")
    assert row.social_links == [
        ("facebook", "Facebook", ""),
        ("instagram", "Instagram", "https://example.com/ig"),
        ("youtube", "YouTube", ""),
        ("whatsapp", "WhatsApp", "https://wa.me/919000000000"),
    ]
