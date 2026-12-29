"""The Contact page (PRD page 25, docs/DESIGN.md section 8.13) and the Google Maps link setting.
The enquiry form itself is tested in test_interiors.py: this page uses the same one."""

import json
import re
from collections import Counter
from urllib.parse import quote

import pytest
from django.core import mail
from django.core.exceptions import ValidationError
from django.test import Client

from content.contact import order_number
from core.models import GOOGLE_MAPS_ERROR, SiteSettings, validate_google_maps_url
from core.tests.test_admin import change_url, owner_client, settings_form, superuser  # noqa: F401
from core.tests.test_interiors import GOOD, NOT_SENT, STATIC, between, css, errors, main
from core.tests.test_ui import fill_settings, parse

CONTACT = "/contact/"
MAPS = "https://maps.app.goo.gl/AbC123xyz"
ORDER = "SAMPLE-ORD/26-27/09002"
FULL = {
    "business_name": "QNC Interior",
    "address_line1": "12 Market Road",
    "address_line2": "Near Town Hall",
    "city": "Kochi",
    "district": "Ernakulam",
    "pincode": "682001",
    "phone": "+91 48400 00000",
    "opening_hours": "Monday to Saturday, 9:30 am to 8 pm",
    "whatsapp_number": "+91 94000 00000",
    "email": "shop@example.com",
}


@pytest.fixture(autouse=True)
def sample_mode(settings):
    settings.SHOW_SAMPLE_CONTENT = True
    settings.PLANNER_ENABLED = False


@pytest.fixture
def fill(django_capture_on_commit_callbacks):
    def save(**values):
        with django_capture_on_commit_callbacks(execute=True):
            fill_settings(**values)

    return save


def whole(client, query=""):
    response = client.get(CONTACT + query)
    assert response.status_code == 200
    return response.content.decode()


def get(client, query=""):
    return main(whole(client, query))


def options(html):
    return re.findall(r"<b>([^<]+)</b>", between(html, 'aria-label="Ways to contact us"'))


def order_query(number):
    return f"?order={quote(number, safe='')}"


def structured(html):
    blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    return {data["@type"]: data for data in map(json.loads, blocks)}


# ---------- The page ----------


@pytest.mark.django_db
def test_sections_in_order(client, fill):
    fill(**FULL)
    html = get(client)
    marks = [
        'id="page-title">Contact us</h1>',
        'aria-label="Ways to contact us"',
        'id="visit"',
        'id="enquiry"',
    ]
    places = [html.index(mark) for mark in marks]
    assert places == sorted(places)
    assert html.count("<h1") == 1
    assert 'id="enquiry-title">Send us an enquiry</h2>' in html


@pytest.mark.django_db
def test_ids_labels_and_links(client, fill):
    fill(**FULL)
    page = whole(client)
    ids = Counter(re.findall(r'\bid="([^"]+)"', page))
    assert [name for name, count in ids.items() if count > 1] == []
    assert set(parse(page).labelled_by) <= set(ids)
    for link in set(re.findall(r'<a [^>]*href="(/[^"#?]*)', main(page))):
        assert client.get(link).status_code == 200, link


@pytest.mark.django_db
def test_seo(client):
    page = whole(client, "?x=1")
    assert "<title>Contact us | QNC Interior</title>" in page
    assert re.search(r'<meta name="description" content="Questions about [^"]+">', page)
    assert '<link rel="canonical" href="http://testserver/contact/">' in page
    names = [i["name"] for i in structured(page)["BreadcrumbList"]["itemListElement"]]
    assert names == ["Home", "Contact us"]


@pytest.mark.django_db
def test_the_banner_picture(client, settings):
    hero = between(get(client), 'class="in-hero ')
    assert "slide-1-1200.jpg" in hero and "slide-1-phone-450.jpg" in hero
    assert "showroom" not in hero  # that picture is in the showroom section
    assert 'fetchpriority="high"' in hero and "Sample picture" in hero
    settings.SHOW_SAMPLE_CONTENT = False
    hero = between(get(client), 'class="in-hero ')
    assert "in-hero--plain" in hero and "<img" not in hero


def test_the_phone_picture_matches_its_size():
    from PIL import Image

    from core.home_sample import PICTURES

    width, height, smaller = PICTURES["slide-1-phone.jpg"]
    folder = STATIC / "images" / "sample"
    with Image.open(folder / "slide-1-phone.jpg") as image:
        assert image.size == (width, height)
    for size in smaller:
        with Image.open(folder / f"slide-1-phone-{size}.jpg") as image:
            assert image.width == size


@pytest.mark.django_db
@pytest.mark.parametrize("samples", [True, False])
def test_no_invented_claims_and_nothing_from_google(client, settings, fill, samples):
    settings.SHOW_SAMPLE_CONTENT = samples
    fill(**FULL)
    page = whole(client)
    assert "<iframe" not in page
    assert not re.search(r'(?:src|srcset|data-[a-z-]+)="[^"]*google', page)
    text = re.sub(r"<[^>]+>", " ", main(page)).replace(FULL["opening_hours"], "")
    for claim in (
        r"₹",
        r"\b(minutes?|hours?|days?|weeks?|24/7|reply|respond|call you back)\b",
        r"\b(award|warranty|guarantee|expert|trusted|best|leading|free)\b",
    ):
        found = [m.group(0) for m in re.finditer(claim, text, flags=re.I)]
        assert [word for word in found if word != "hours"] == [], claim


def test_options_are_rows_on_phones_and_overlap_from_901_px():
    rules = css()
    phones, desktop = rules.split(".in-hero--contact .in-hero__text { min-height", 1)
    assert ".in-contact { padding-inline: 0; }" in phones
    assert ".in-contact { position: relative; z-index: 3; margin-top: -2.75rem;" in desktop


# ---------- Site settings: filled in and blank ----------


@pytest.mark.django_db
def test_every_option_and_its_link(client, fill):
    fill(**FULL, google_maps_url=MAPS)
    html = get(client)
    assert options(html) == ["Call", "WhatsApp", "Email", "Get directions"]
    panel = between(html, 'aria-label="Ways to contact us"')
    assert re.findall(r'href="([^"]+)"', panel) == [
        "tel:+914840000000",
        "https://wa.me/919400000000",
        "mailto:shop@example.com",
        MAPS,
    ]
    assert f'href="{MAPS}" target="_blank" rel="noopener"' in panel
    showroom = between(html, 'id="visit"')
    assert "12 Market Road, Near Town Hall" in showroom and FULL["opening_hours"] in showroom
    assert showroom.count(f'href="{MAPS}"') == 2  # the picture and the button


@pytest.mark.django_db
@pytest.mark.parametrize(
    "blank, option",
    [("phone", "Call"), ("whatsapp_number", "WhatsApp"), ("email", "Email")],
)
def test_a_blank_detail_hides_its_option(client, fill, blank, option):
    fill(**{**FULL, blank: ""})
    left = options(get(client))
    assert option not in left and len(left) == 3


@pytest.mark.django_db
def test_no_address_hides_the_showroom_and_directions(client, fill):
    blank = dict.fromkeys(("address_line1", "address_line2", "city", "district", "pincode"), "")
    fill(**{**FULL, **blank})
    page = whole(client)
    assert options(page) == ["Call", "WhatsApp", "Email"]
    assert 'id="visit"' not in page and "/contact/#visit" not in page
    # The link alone is enough for directions.
    fill(google_maps_url=MAPS)
    assert options(get(client))[-1] == "Get directions"


@pytest.mark.django_db
def test_blank_opening_hours_are_hidden(client, fill):
    fill(**{**FULL, "opening_hours": ""})
    assert "Opening hours" not in get(client)


@pytest.mark.django_db
def test_nothing_filled_in(client, settings):
    SiteSettings.load()
    html = get(client)
    assert "in-contact" not in html and 'id="visit"' not in html and "data-enquiry-form" in html
    settings.SHOW_SAMPLE_CONTENT = False
    html = get(client)
    assert "Our contact details will be added here soon." in html and "<form" not in html


# ---------- The enquiry ----------


@pytest.mark.django_db
def test_the_shared_form_without_its_own_contact_list(client, fill):
    fill(**FULL)
    html = get(client)
    enquiry = html[html.index('id="enquiry"') :]
    assert 'class="in-ways"' not in enquiry and f'href="{CONTACT}"' not in enquiry
    assert enquiry.count('name="room"') == 4 and "Which room?" in enquiry
    assert f'action="{CONTACT}#enquiry"' in enquiry


@pytest.mark.django_db
def test_sent_once_and_nothing_saved(client, caplog):
    response = client.post(CONTACT, {**GOOD, "message": "Private words"})
    assert response.status_code == 302 and response["Location"] == f"{CONTACT}#enquiry"
    assert mail.outbox == []
    assert "Private words" not in json.dumps(dict(client.session.items())) + caplog.text
    assert NOT_SENT in get(client)
    assert NOT_SENT not in get(client)


@pytest.mark.django_db
def test_errors_csrf_and_honeypot(client):
    assert set(errors(client.post(CONTACT, {}))) == {"name", "phone", "consent"}
    assert Client(enforce_csrf_checks=True).post(CONTACT, GOOD).status_code == 403
    assert client.post(CONTACT, {"website": "http://spam.example"}).status_code == 302


@pytest.mark.django_db
def test_limits_are_shared_with_home_interior(client):
    for number in range(5):
        path = (CONTACT, "/home-interior/")[number % 2]
        assert client.post(path, GOOD, REMOTE_ADDR=f"10.0.0.{number}").status_code == 302
    assert "Too many enquiries" in errors(client.post(CONTACT, GOOD))["__all__"][0]


@pytest.mark.django_db
def test_no_form_without_sample_content(client, settings, fill):
    settings.SHOW_SAMPLE_CONTENT = False
    fill(**FULL)
    html = get(client)
    enquiry = html[html.index('id="enquiry"') :]
    assert "Online enquiries open soon" in enquiry and "<form" not in enquiry
    assert re.findall(r'<a class="btn[^>]*href="([^"]+)"', enquiry) == [
        "https://wa.me/919400000000",
        "tel:+914840000000",
        "mailto:shop@example.com",
    ]
    assert client.post(CONTACT, GOOD)["Location"] == f"{CONTACT}#enquiry"
    fill(phone="", whatsapp_number="", email="")
    assert "please come to the showroom" in get(client)


# ---------- ?order= ----------


@pytest.mark.parametrize(
    "value, number",
    [
        (ORDER, ORDER),
        ("ORD/26-27/00001", "ORD/26-27/00001"),
        (" ord/99-00/12345 ", "ORD/99-00/12345"),
        ("ORD/26-28/00001", ""),
        ("ORD/26-27/1", ""),
        ("INV/26-27/00001", ""),
        ("ORD/26-27/00001<script>", ""),
        ("ORD/26-27/00001 call this number", ""),
        ("ORD/26-27/٠٠٠٠١", ""),
        ("x" * 5000, ""),
        ("", ""),
        (None, ""),
    ],
)
def test_order_number_format(value, number):
    assert order_number(value) == number


@pytest.mark.django_db
def test_an_order_link_starts_the_message(client):
    html = get(client, order_query(ORDER))
    assert f"About order {ORDER}: </textarea>" in html
    assert "Which room?" not in html and 'name="room"' not in html
    # Nothing from the order itself (a real sample order).
    for private in ("Sample Courier", "Dispatched", "SMPL", "₹", "98123"):
        assert private not in html
    # A number with the right format that doesn't exist looks the same.
    other = get(client, order_query("ORD/26-27/99999"))
    assert "About order ORD/26-27/99999: </textarea>" in other


@pytest.mark.django_db
def test_an_order_link_is_kept_through_a_mistake(client):
    path = CONTACT + order_query(ORDER)
    html = get(client, order_query(ORDER))
    action = re.search(r'<form class="in-form" action="([^"]+)"', html).group(1)
    assert action == f"{path}#enquiry"
    response = client.post(path, {"message": f"About order {ORDER}: where is it?"})
    html = main(response.content.decode())
    assert "where is it?</textarea>" in html and "Which room?" not in html
    assert client.post(path, GOOD)["Location"] == f"{CONTACT}#enquiry"


@pytest.mark.django_db
@pytest.mark.parametrize("value", ["hello", '"><script>alert(1)</script>', "ORD/26-27/1"])
def test_a_wrong_order_link_is_ignored(client, value):
    html = get(client, order_query(value))
    assert "About order" not in html and "Which room?" in html and "alert(1)" not in html


# ---------- Structured data ----------


@pytest.mark.django_db
def test_business_data_only_with_real_details(client, settings, fill):
    fill(**{**FULL, "address_line1": "12 </script> Road"})
    assert "FurnitureStore" not in whole(client)  # sample content is on
    settings.SHOW_SAMPLE_CONTENT = False
    page = whole(client)
    assert "12 </script>" not in page
    assert structured(page)["FurnitureStore"] == {
        "@context": "https://schema.org",
        "@type": "FurnitureStore",
        "name": "QNC Interior",
        "url": "http://testserver/contact/",
        "telephone": "+914840000000",
        "address": {
            "@type": "PostalAddress",
            "streetAddress": "12 </script> Road, Near Town Hall",
            "addressLocality": "Kochi",
            "addressRegion": "Kerala",
            "postalCode": "682001",
            "addressCountry": "IN",
        },
    }


@pytest.mark.django_db
@pytest.mark.parametrize("blank", ["business_name", "address_line1", "city", "pincode", "phone"])
def test_no_business_data_with_a_detail_missing(client, settings, fill, blank):
    settings.SHOW_SAMPLE_CONTENT = False
    fill(**{**FULL, blank: ""})
    assert "FurnitureStore" not in whole(client)


# ---------- The Google Maps link ----------


@pytest.mark.parametrize(
    "url",
    [
        MAPS,
        "https://goo.gl/maps/AbC123",
        "https://maps.google.com/?cid=123",
        "https://google.com/maps?q=QNC",
        "https://google.co.in/maps?q=QNC",
        "https://www.google.co.in/maps/place/QNC+Interior/",
        "https://www.google.com/maps/place/QNC+Interior/@9.93,76.26,17z/data=!3m1!4b1",
    ],
)
def test_google_maps_links_are_accepted(url):
    validate_google_maps_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "http://maps.app.goo.gl/AbC123",
        "https://example.com/maps",
        "https://google.com/search?q=maps",
        "https://google.com/mapsx",
        "https://www.google.co.in/search?q=maps",
        "https://google.co.in/url?q=https://example.com/maps",
        "http://google.co.in/maps",
        "https://google.co.in.example.com/maps",
        "https://goo.gl/AbC123",
        "https://maps.google.com.example.com/maps",
        "https://evilgoogle.com/maps",
        "https://google.com@example.com/maps",
        "https://user@google.com/maps",
        "https://google.com:8443/maps",
        "https://google.com:x/maps",
        "https://google.com/maps/../url?q=https://example.com",
        "https://google.com/maps/%2e%2e/url?q=https://example.com",
        "https://example.com\\@google.com/maps",
        "javascript:alert(1)//google.com/maps",
    ],
)
def test_other_links_are_refused(url):
    with pytest.raises(ValidationError, match="Enter a Google Maps link"):
        validate_google_maps_url(url)


@pytest.mark.django_db
def test_the_admin_form(owner_client):  # noqa: F811
    assert "Google Maps link" in owner_client.get(change_url()).content.decode()
    response = owner_client.post(
        change_url(), settings_form(google_maps_url="https://example.com/maps")
    )
    form = response.context["adminform"].form
    assert form.errors["google_maps_url"] == [GOOGLE_MAPS_ERROR]
    # Typed without https://, it is added.
    response = owner_client.post(change_url(), settings_form(google_maps_url=MAPS[8:]))
    assert response.status_code == 302
    assert SiteSettings.objects.get().google_maps_url == MAPS


@pytest.mark.django_db
def test_directions_use_the_link_or_search(fill):
    fill(**FULL)
    assert SiteSettings.load().directions_url.startswith("https://www.google.com/maps/search/?")
    fill(google_maps_url=MAPS)
    assert SiteSettings.load().directions_url == MAPS
