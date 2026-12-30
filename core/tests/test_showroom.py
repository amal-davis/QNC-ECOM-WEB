"""Visit our showroom (S1, approved showroom section design): data from SiteSettings, blank
lines hidden, the directions and tel: links, the picture, layout, motion and contrast."""

import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from django.conf import settings as django_settings
from django.template.loader import render_to_string

from core import home_sample
from core.models import SiteSettings
from core.tests.test_contrast import NON_TEXT, TEXT, contrast, read_colours
from core.tests.test_home import get_home, section
from core.tests.test_ui import fill_settings, parse

STATIC = Path(django_settings.BASE_DIR) / "static"
MARKER = 'id="showroom-title"'

FULL = {
    "business_name": "QNC Interior",
    "address_line1": "12/345 MG Road",
    "address_line2": "Near Town Hall",
    "city": "Kochi",
    "district": "Ernakulam",
    "pincode": "682011",
    "phone": "+91 98470 12345",
    "opening_hours": "Monday to Saturday, 9:30 am to 8 pm",
}


@pytest.fixture
def fill(django_capture_on_commit_callbacks):
    """Save SiteSettings and clear its cache, as the admin does."""

    def apply(**values):
        with django_capture_on_commit_callbacks(execute=True):
            fill_settings(**values)

    return apply


def showroom_html(client):
    html = get_home(client)
    return section(html, MARKER) if MARKER in html else None


# ---------- On the home page ----------


@pytest.mark.django_db
def test_section_with_all_details(client, fill):
    fill(**FULL)
    html = showroom_html(client)
    assert '<h2 id="showroom-title">Visit our showroom</h2>' in html
    assert "Sit on the sofas, open the almirahs and see the finishes before you order." in html
    # Address on two lines: street, then town, district, state and PIN.
    assert "<dd>12/345 MG Road, Near Town Hall<br>Kochi, Ernakulam, Kerala 682011</dd>" in html
    assert "<dd>Monday to Saturday, 9:30 am to 8 pm</dd>" in html
    assert "<dd>+91 98470 12345</dd>" in html
    for label in ("Address", "Opening hours", "Phone"):
        assert f"<dt>{label}</dt>" in html
    assert ">Get directions<" in html
    assert '<a class="btn btn--night" href="tel:+919847012345">Call the showroom</a>' in html


@pytest.mark.django_db
def test_other_pages_keep_the_shared_section(client, fill):
    """Home interior, Contact and About show the same details in home/showroom.html."""
    fill(**FULL)
    for path in ("/home-interior/", "/contact/", "/about/"):
        html = client.get(path).content.decode()
        html = html[html.index('class="showroom') :]
        assert "<dd>12/345 MG Road, Near Town Hall<br>Kochi, Ernakulam, Kerala 682011</dd>" in html
        for label in ("Address", "Opening hours", "Phone"):
            assert re.search(
                rf"<dt><svg[^>]*aria-hidden=\"true\".*?</svg>\s*{label}</dt>", html, re.S
            ), label
        second = (
            '<a class="btn btn--secondary" href="/contact/">Contact us</a>',
            '<a class="btn btn--secondary" href="tel:+919847012345">Call the showroom</a>',
        )
        assert any(button in html for button in second), path


@pytest.mark.django_db
def test_section_sits_between_interiors_and_help(client, fill):
    fill(**FULL)
    html = get_home(client)
    assert html.index('id="home-interior"') < html.index(MARKER) < html.index('id="home-help"')


@pytest.mark.django_db
def test_blank_lines_are_hidden(client, fill):
    fill(**{**FULL, "address_line2": "", "district": "", "opening_hours": "", "phone": ""})
    html = showroom_html(client)
    assert "<dd>12/345 MG Road<br>Kochi, Kerala 682011</dd>" in html
    assert "Opening hours" not in html
    assert "Phone" not in html
    assert "tel:" not in html and "Call the showroom" not in html
    assert "Get directions" in html


@pytest.mark.django_db
def test_district_same_as_city_is_written_once(fill):
    fill(**{**FULL, "city": "Thrissur", "district": "Thrissur"})
    assert SiteSettings.load().address_lines[1] == "Thrissur, Kerala 682011"


@pytest.mark.django_db
def test_address_on_one_line_when_there_is_no_street(fill):
    fill(**{**FULL, "address_line1": "", "address_line2": ""})
    assert SiteSettings.load().address_lines == ["Kochi, Ernakulam, Kerala 682011"]


@pytest.mark.django_db
def test_hidden_without_an_address(client, fill):
    # Phone and hours alone are not enough.
    fill(phone=FULL["phone"], opening_hours=FULL["opening_hours"], business_name="QNC")
    html = get_home(client)
    assert "Visit our showroom" not in html
    main = html.split("<main", 1)[1].split("</main>", 1)[0]
    # A sample review mentions the showroom: leave the reviews section out.
    if 'id="home-reviews"' in main:
        main = main.replace(section(main, 'id="home-reviews"'), "")
    assert "showroom" not in main


@pytest.mark.django_db
def test_hidden_with_empty_settings(client):
    html = get_home(client)
    assert "Visit our showroom" not in html
    assert "maps/search" not in html


# ---------- Links ----------


@pytest.mark.django_db
def test_directions_link_is_encoded_and_opens_in_a_new_tab(client, fill):
    fill(**{**FULL, "business_name": "QNC Interior & Co", "address_line2": "Opp. St. Mary's #2"})
    url = SiteSettings.load().directions_url
    parts = urlsplit(url)
    assert (parts.scheme, parts.netloc, parts.path) == ("https", "www.google.com", "/maps/search/")
    # Nothing unsafe is left unencoded in the query.
    assert re.fullmatch(r"[A-Za-z0-9%=&+._\-]*", parts.query), parts.query
    assert "&" not in parts.query.replace("&query=", "")
    assert "#" not in url and " " not in url and "'" not in url
    query = parse_qs(parts.query)
    assert query["api"] == ["1"]
    assert query["query"] == [
        "QNC Interior & Co, 12/345 MG Road, Opp. St. Mary's #2, Kochi, Ernakulam, Kerala 682011"
    ]
    html = showroom_html(client)
    escaped = url.replace("&", "&amp;")
    assert (
        f'<a class="btn btn--night" href="{escaped}" target="_blank" rel="noopener">Get directions'
    ) in html
    assert "(opens Google Maps in a new tab)" in html
    # No map is embedded on any page.
    assert "<iframe" not in html


@pytest.mark.parametrize(
    "phone, url",
    [
        ("+91 98470 12345", "tel:+919847012345"),
        ("0484-2345678", "tel:04842345678"),
        ("(0484) 234 5678", "tel:04842345678"),
        (" +914842345678 ", "tel:+914842345678"),
        ("", ""),
        ("--", ""),
    ],
)
def test_tel_link(phone, url):
    assert SiteSettings(phone=phone).phone_url == url


@pytest.mark.django_db
def test_no_link_to_the_planner(client, fill, settings):
    settings.PLANNER_ENABLED = False
    fill(**FULL)
    assert "/planner" not in showroom_html(client)
    settings.PLANNER_ENABLED = True
    assert "/planner" not in showroom_html(client)


# ---------- Picture ----------


@pytest.mark.django_db
def test_home_page_has_its_own_picture(client, fill):
    fill(**FULL)
    html = showroom_html(client)
    assert "band-showroom-desktop-" in html and "band-showroom-phone-" in html
    assert "showroom__" not in html and "images/sample/" not in html


def test_picture_is_lazy_sized_with_srcset_and_empty_alt():
    html = render_to_string(
        "home/showroom.html", {"s": SiteSettings(**FULL), "image": home_sample.showroom_image()}
    )
    img = re.search(r"<img [^>]*>", html).group(0)
    assert 'alt=""' in img and 'loading="lazy"' in img
    assert 'width="2000" height="1150"' in img
    assert "/static/images/sample/showroom.jpg" in img
    for width in (600, 1000, 1400, 2000):
        assert f" {width}w" in img
    # The picture link duplicates "Get directions", so keyboards and screen readers skip it.
    assert re.search(r'<a class="showroom__media" [^>]*tabindex="-1" aria-hidden="true"', html)


def test_picture_path_comes_from_home_sample():
    image = home_sample.showroom_image()
    assert image["url"].endswith("/images/sample/showroom.jpg")
    assert image["alt"] == ""
    sample = STATIC / "images" / "sample"
    for name in ("showroom.jpg", "showroom-600.jpg", "showroom-1000.jpg", "showroom-1400.jpg"):
        assert (sample / name).exists(), name


def test_template_never_uses_sample_contact_details():
    for name in ("showroom.html", "showroom_band.html"):
        template = Path(django_settings.BASE_DIR, "templates", "home", name).read_text()
        assert "home_sample" not in template.split("{% endcomment %}", 1)[1]
        assert "[" not in template.split("{% endcomment %}", 1)[1]


# ---------- Reuse and /ui/ ----------


@pytest.mark.django_db
def test_template_renders_on_its_own_with_a_section_id():
    row = SiteSettings(**FULL)
    html = render_to_string(
        "home/showroom.html",
        {"s": row, "image": home_sample.showroom_image(), "section_id": "contact-showroom"},
    )
    page = parse(html)
    assert page.ids == ["contact-showroom-title"]
    assert "Call the showroom" in html
    assert render_to_string("home/showroom.html", {"s": SiteSettings()}).strip() == ""


@pytest.mark.django_db
def test_ui_preview_shows_full_and_address_only_and_hides_empty(client, settings):
    settings.DEBUG = True
    html = client.get("/ui/").content.decode()
    assert 'href="#ui-showroom"' in html
    assert html.count('<h2 id="ui-showroom-full-title">Visit our showroom</h2>') == 1
    assert html.count('<h2 id="ui-showroom-address-title">Visit our showroom</h2>') == 1
    assert "ui-showroom-empty-title" not in html
    full = section(html, 'id="ui-showroom-full-title"')
    assert "Opening hours" in full and "Call the showroom" in full
    address = section(html, 'id="ui-showroom-address-title"')
    assert "Opening hours" not in address and "Call the showroom" not in address
    assert "/planner" not in full + address


# ---------- Layout, motion and contrast ----------


def css():
    return re.sub(r"/\*.*?\*/", "", (STATIC / "css" / "home.css").read_text(), flags=re.S)


def compact(text):
    return re.sub(r"\s+", " ", text)


def test_layout_matches_the_design():
    home = compact(css())
    # Phones: picture, then the card 44 px up over it, 14 px in from each side.
    assert (
        ".showroom__card { position: relative; z-index: 1; margin: -2.75rem min(0.875rem, 4.4vw) 0;"
        in home
    )
    assert "aspect-ratio: 1.35; object-position: 40% 50%;" in home
    assert ".showroom__actions .btn { flex: 1 1 9.375rem; }" in home
    # From 901 px: picture on columns 1 to 9, card on 8 to 12, hanging below the picture.
    desktop = home[home.index("@media (min-width: 56.3125em) { .showroom {") :]
    assert ".showroom__media { grid-column: 1 / 10; grid-row: 1; }" in desktop
    assert "grid-column: 8 / 13; grid-row: 1; margin: 0 0 clamp(-3.5rem, -4vw, -2rem);" in desktop
    assert "aspect-ratio: 2000 / 1150;" in desktop


def test_card_rises_after_the_door_only_with_motion():
    home = compact(css())
    rule = re.search(r"\.motion \.showroom__card \{([^}]*)\}", home).group(1)
    assert "opacity: 0;" in rule and "translateY(2.5rem)" in rule
    assert "opacity 0.6s 0.25s" in rule and "0.8s cubic-bezier(0.2, 0.75, 0.2, 1) 0.25s" in rule
    # Inside the reduced-motion guard (test_motion checks every hiding rule in home.css).
    guard = home.index("@media screen and (prefers-reduced-motion: no-preference)")
    assert home.index(".motion .showroom__card") > guard
    js = (STATIC / "js" / "interiors.js").read_text(encoding="utf-8")
    assert 'mark(".showroom__media", "motion-door", 0, 1);' in js
    assert 'mark(".showroom", "", 0, 1);' in js


@pytest.mark.parametrize(
    "foreground, minimum, used_for",
    [
        ("white", TEXT, "heading, address, hours and phone"),
        ("navy-link", TEXT, "lead line"),
        ("navy-small", TEXT, "Address, Opening hours and Phone labels (14 px)"),
        ("amber", NON_TEXT, "icons"),
    ],
)
def test_contrast_on_the_navy_card(foreground, minimum, used_for):
    colours = read_colours()
    ratio = contrast(colours[foreground], colours["navy"])
    assert ratio >= minimum, f"{foreground} on navy ({used_for}): {ratio:.2f}:1"


def test_card_colours_are_the_checked_ones():
    home = compact(css())
    assert "background: var(--color-navy); color: var(--color-white);" in home
    assert (
        ".showroom__lead { max-width: 30em; margin: 0.75rem 0 0; color: var(--color-navy-link); }"
        in home
    )
    assert "color: var(--color-navy-small);" in home
