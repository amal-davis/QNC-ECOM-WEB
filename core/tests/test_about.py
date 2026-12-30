"""The About page: QNC's own text or tagged sample text, closed on production until the needed
text is there, business details only from site settings (docs/DESIGN.md section 8.16)."""

import dataclasses
import json
import re

import pytest
from django.contrib.auth.models import AnonymousUser

from content import about
from core.models import gstin_check_character
from core.tests.test_policies import run_check
from core.tests.test_ui import fill_settings, parse

URL = "/about/"
BOX = "[Text from QNC]"
TAG = '<span class="in-sample">Sample text</span>'
GSTIN = "32ABCDE1234F1Z" + gstin_check_character("32ABCDE1234F1Z")
SHOP = {
    "business_name": "Example Shop",
    "legal_name": "Example Legal Name",
    "gstin": GSTIN,
    "address_line1": "12 Example Road",
    "address_line2": "Example Building",
    "city": "Kochi",
    "district": "Ernakulam",
    "pincode": "682001",
    "phone": "+914840000000",
    "email": "shop@example.com",
    "whatsapp_number": "+919400000000",
    "facebook_url": "https://facebook.com/example",
}


@pytest.fixture
def fill(db, django_capture_on_commit_callbacks):
    def save(**values):
        with django_capture_on_commit_callbacks(execute=True):
            fill_settings(**values)

    return save


@pytest.fixture
def production(settings):
    settings.SHOW_SAMPLE_CONTENT = False
    settings.DEBUG = False


@pytest.fixture
def write(monkeypatch):
    def save(*keys, text="First <text>.\n\nSecond text.\n\n- One\n- Two"):
        for key in keys:
            section = dataclasses.replace(about.SECTIONS[key], text=text)
            monkeypatch.setitem(about.SECTIONS, key, section)

    return save


def get(client):
    response = client.get(URL)
    assert response.status_code == 200
    return response.content.decode()


def main(html):
    return html[html.index("<main") : html.index("</main>")]


def data(html):
    found = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    return {item["@type"]: item for item in map(json.loads, found)}


def sample_lines():
    texts = "\n".join(about.SAMPLE_TEXT.values()).splitlines()
    return [line.removeprefix("- ") for line in texts if line]


def about_links(client, path="/"):
    return re.findall(r'<a href="/about/">About</a>', client.get(path).content.decode())


# ---------- Sample mode ----------


@pytest.mark.django_db
def test_sample_mode_shows_tagged_sample_text(client):
    html = get(client)
    assert '<h1 id="page-title">About us</h1>' in html
    assert '<meta name="robots" content="noindex">' in html
    # A tag for each text, and a box only for the blank business details.
    assert set(about.SAMPLE_TEXT) == set(about.SECTIONS)
    assert main(html).count(TAG) == len(about.SECTIONS)
    assert main(html).count(BOX) == 1
    for line in sample_lines():
        assert line in main(html), line
    page = parse(html)
    assert len(page.ids) == len(set(page.ids))
    assert "images/sample" in main(html) and "Sample picture" in html
    assert "Organization" not in data(html) and "BreadcrumbList" in data(html)
    assert about_links(client)


@pytest.mark.django_db
def test_the_sections_come_in_order(client, fill):
    fill(**SHOP)
    html = main(get(client))
    titles = re.findall(r"<h[12][^>]*>([^<]+)<", html)
    assert titles[0] == "About us"
    assert titles[1:5] == ["Who we are", "What we make and sell", "How we work"] + ["Our values"]
    assert titles[6:] == ["Visit our showroom", "Business details"]
    assert 'id="plan"' in html


@pytest.mark.django_db
def test_each_picture_shows_once(client, fill):
    fill(**SHOP)
    pictures = re.findall(r'<img[^>]* src="([^"]*images/sample[^"]*)"', main(get(client)))
    assert pictures and len(pictures) == len(set(pictures))


@pytest.mark.django_db
def test_qnc_text_replaces_the_sample_and_its_tag(client, write):
    write("story")
    body = main(get(client))
    assert "First &lt;text&gt;." in body and "Quality Never Compromise" not in body
    assert body.count(TAG) == len(about.SECTIONS) - 1


@pytest.mark.django_db
def test_a_text_with_no_sample_gets_a_box(client, monkeypatch):
    monkeypatch.delitem(about.SAMPLE_TEXT, "work")
    body = main(get(client))
    assert about.SECTIONS["work"].needed in body and body.count(BOX) == 2


def test_the_page_makes_no_claims():
    """Nothing invented: no year, number, award or promise, in the text or in what a box asks."""
    for section in (*about.SECTIONS.values(), about.BUSINESS):
        words = f"{section.title} {section.needed} {section.text}"
        assert not section.text, f"{section.key}: only QNC's approved text goes here"
        assert not re.search(r"\d|award|since|best|trusted|guarantee|\bfree\b", words, re.I), words


# ---------- Production ----------


@pytest.mark.django_db
@pytest.mark.parametrize("left", [*about.REQUIRED, None])
def test_production_is_closed_until_every_needed_text_is_there(client, production, write, left):
    write(*(key for key in about.REQUIRED if key != left))
    status = 404 if left else 200
    assert client.get(URL).status_code == status
    # The footer follows the same check, on every page.
    for path in ("/", "/contact/", "/no-such-page/"):
        assert bool(about_links(client, path)) is not bool(left), path


@pytest.mark.django_db
def test_sample_text_never_opens_or_reaches_production(client, production, write):
    """With only sample text the page is a 404; with QNC's text none of the sample shows."""
    assert about.SAMPLE_TEXT and not about.is_open() and about.url() == ""
    assert client.get(URL).status_code == 404 and not about_links(client)
    write(*about.REQUIRED)
    html = get(client)
    assert "Sample text" not in html and "Our values" not in html
    for path in ("/", URL, "/home-interior/", "/contact/"):
        page = client.get(path).content.decode()
        for line in sample_lines():
            assert line not in page, (path, line)


@pytest.mark.django_db
def test_blank_text_is_not_text(client, production, write):
    write(*about.REQUIRED, text=" \n ")
    assert client.get(URL).status_code == 404


@pytest.mark.django_db
def test_production_with_the_needed_text_only(client, production, write):
    write(*about.REQUIRED)
    html = get(client)
    body = main(html)
    assert "noindex" not in html and BOX not in html
    assert "First &lt;text&gt;." in body and "<li>One</li>" in body
    for hidden in ("How we work", "Our team and values", "Business details", "Visit our showroom"):
        assert hidden not in body, hidden
    assert "in-room--plain" in body and "about-panel" in body and "link-tiles" in body
    for gone in ("images/sample", "pic-empty", "Sample", "category-panels"):
        assert gone not in body, gone


@pytest.mark.django_db
@pytest.mark.parametrize("key", about.OPTIONAL)
def test_an_optional_section_shows_alone(client, production, write, key):
    write(*about.REQUIRED, key)
    body = main(get(client))
    for name in about.OPTIONAL:
        assert (about.SECTIONS[name].title in body) is (name == key)


@pytest.mark.django_db
def test_business_details_come_from_site_settings(client, production, write, fill):
    write(*about.REQUIRED)
    fill(**SHOP)
    body = main(get(client))
    details = body[body.index('id="business"') :]
    assert "Example Legal Name" in details and f'<dd class="code">{GSTIN}</dd>' in details
    assert "12 Example Road, Example Building<br>Kochi, Ernakulam, Kerala 682001" in details
    fill(gstin="", office_address="Head Office\nOther Road")
    body = main(get(client))
    details = body[body.index('id="business"') :]
    assert "GSTIN" not in details and "Head Office<br>Other Road" in details


@pytest.mark.django_db
def test_every_link_on_the_page_works(client, production, write, fill):
    write(*about.SECTIONS)
    fill(**SHOP)
    hrefs = parse(main(get(client))).hrefs
    assert {"/shop/", "/home-interior/", "/home-interior/#enquiry", "/contact/"} <= set(hrefs)
    for href in {h.split("#")[0] for h in hrefs if h.startswith("/")}:
        assert client.get(href).status_code == 200, href
    assert 'id="enquiry"' in client.get("/home-interior/").content.decode()


@pytest.mark.django_db
def test_the_3d_band_follows_the_planner(client, settings):
    settings.PLANNER_ENABLED = False
    body = main(get(client))
    assert "Opening soon" in body and "/planner/" not in body and 'href="#enquiry"' not in body
    settings.PLANNER_ENABLED = True
    body = main(get(client))
    assert "/planner/?room=kitchen" in body and "Opening soon" not in body


# ---------- Organization, for search engines ----------


@pytest.mark.django_db
def test_organization_only_from_real_settings(client, production, write, fill):
    write(*about.REQUIRED)
    assert "Organization" not in data(get(client))
    fill(business_name="Example Shop")
    assert "Organization" not in data(get(client))
    fill(legal_name="</script><b>")
    assert data(get(client))["Organization"]["legalName"] == "</script><b>"
    fill(**SHOP)
    found = data(get(client))["Organization"]
    assert found.pop("logo").startswith("http://testserver/")
    assert found == {
        "@context": "https://schema.org",
        "@type": "Organization",
        "name": "Example Shop",
        "legalName": "Example Legal Name",
        "url": "http://testserver/",
        "telephone": "+914840000000",
        "email": "shop@example.com",
        "address": {
            "@type": "PostalAddress",
            "streetAddress": "12 Example Road, Example Building",
            "addressLocality": "Kochi",
            "addressRegion": "Kerala",
            "postalCode": "682001",
            "addressCountry": "IN",
        },
        "sameAs": ["https://facebook.com/example"],
    }


@pytest.mark.django_db
def test_no_organization_in_sample_mode(client, write, fill):
    write(*about.SECTIONS)
    fill(**SHOP)
    html = get(client)
    assert "Organization" not in data(html) and BOX not in main(html)


# ---------- launch_check ----------


@pytest.mark.django_db
def test_launch_check_lists_the_texts_and_photos(write):
    text, _ = run_check()
    for key, section in about.SECTIONS.items():
        assert f"[ ] {section.title}: {section.needed}" in text, key
    for photo in ("banner, a wide and a tall photo", "who we are", "the showroom"):
        assert f"[ ] About us: {photo}" in text
    assert "/about/: still says" not in text
    write(*about.SECTIONS)
    text, _ = run_check()
    assert "About page text" not in text and "About page sections" not in text


def test_the_footer_link_needs_no_visitor(rf, settings):
    """Pages drawn without a visitor's session get the same link."""
    from core.context_processors import site

    request = rf.get("/")
    request.user = AnonymousUser()
    assert str(site(request)["about_url"]) == URL
    settings.SHOW_SAMPLE_CONTENT = False
    assert not site(request)["about_url"]
