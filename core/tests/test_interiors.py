"""The Home interior pages and their enquiry form (PRD pages 4 and 5, CON-07, docs/DESIGN.md
section 8.12). Sample mode until S2: nothing is saved or sent."""

import json
import re
from collections import Counter
from pathlib import Path

import pytest
from django.conf import settings as django_settings
from django.core import mail
from django.test import Client
from django.urls import reverse

from accounts import ratelimit
from content import interiors
from content.forms import CONSENT, CONSENT_HELP, EnquiryForm
from core import nav_sample
from core.models import SiteSettings
from core.tests.test_motion import css_rules
from core.tests.test_static_export import load_script
from core.tests.test_ui import fill_settings, parse

HUB = "/home-interior/"
ROOMS = {
    "kitchen": ("Kitchen", "kitchen"),
    "bedroom": ("Bedroom", "bedroom"),
    "dining": ("Dining", "dining"),
    "living-room": ("Living room", "living"),
}
PATHS = [HUB, *(f"{HUB}{slug}/" for slug in ROOMS)]
NOT_SENT = "Sample: this enquiry was not sent"
GOOD = {"name": "Asha Menon", "phone": "98765 43210", "consent": "on"}
STATIC = Path(django_settings.BASE_DIR) / "static"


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


def main(html):
    return html[html.index("<main") : html.index("</main>")]


def get(client, path):
    response = client.get(path)
    assert response.status_code == 200, path
    return main(response.content.decode())


def send(client, path=HUB, **values):
    return client.post(path, {**GOOD, **values})


def errors(response):
    assert response.status_code == 200
    return dict(response.context["form"].errors)


ADDRESS = {"address_line1": "12 Market Road", "city": "Kochi", "pincode": "682001"}


def between(html, start, end="</section>"):
    html = html[html.index(start) :]
    return html[: html.index(end)]


def css():
    return (STATIC / "css" / "interiors.css").read_text(encoding="utf-8")


# ---------- Pages ----------


def test_urls():
    assert reverse("content:home_interior") == HUB
    assert reverse("content:home_interior_room", args=["living-room"]) == f"{HUB}living-room/"


@pytest.mark.django_db
@pytest.mark.parametrize("path", PATHS)
def test_every_page_loads(client, path):
    html = get(client, path)
    assert html.count("<h1") == 1
    assert "This page is being prepared." not in html


@pytest.mark.django_db
@pytest.mark.parametrize("room", ["garage", "living", "Kitchen"])
def test_unknown_rooms_are_404(client, room):
    assert client.get(f"{HUB}{room}/").status_code == 404
    assert client.post(f"{HUB}{room}/", GOOD).status_code == 404


def test_the_menu_and_the_pages_have_the_same_rooms():
    assert nav_sample.ROOMS == [(room["name"], room["slug"]) for room in interiors.ROOMS]


@pytest.mark.django_db
def test_hub_sections_in_order(client, fill):
    fill(**ADDRESS)
    html = get(client, HUB)
    ids = ["page-title", "rooms-title", "plan-title", "enquiry-title", "showroom-title"]
    places = [html.index(f'id="{name}"') for name in ids]
    assert places == sorted(places)
    assert '<h1 id="page-title">Interiors, room&nbsp;by&nbsp;room</h1>' in html
    room_bar = between(html, 'class="container in-bar-rooms"', "</nav>")
    assert re.findall(r'href="([^"]+)"', room_bar) == [f"{HUB}{slug}/" for slug in ROOMS]
    assert places[0] < html.index('class="container in-bar-rooms"') < places[1]
    assert "Not sure what fits?" not in html


@pytest.mark.django_db
def test_room_spreads_alternate_sides(client):
    spreads = re.findall(r'<article class="([^"]+)">(.*?)</article>', get(client, HUB), re.S)
    flip = "in-spread in-spread--flip"
    assert [classes for classes, _ in spreads] == ["in-spread", flip, "in-spread", flip]
    for (_, html), (slug, (name, _)) in zip(spreads, ROOMS.items(), strict=True):
        assert f"<h3>{name}</h3>" in html
        assert f'href="{HUB}{slug}/">See {name.lower()} ideas</a>' in html
        # The picture repeats the button's link, so only a mouse uses it.
        assert f'href="{HUB}{slug}/" tabindex="-1" aria-hidden="true">' in html


@pytest.mark.django_db
@pytest.mark.parametrize("slug", ROOMS)
def test_room_sections_in_order(client, slug):
    html = get(client, f"{HUB}{slug}/")
    ids = ["page-title", "photos-title", "plan-title", "enquiry-title", "others-title"]
    places = [html.index(f'id="{name}"') for name in ids]
    assert places == sorted(places)
    assert f'<h1 id="page-title">{ROOMS[slug][0]}</h1>' in html
    expected = [f"{HUB}{other}/" for other in ROOMS if other != slug]
    top = between(html, 'class="in-room__others"', "</nav>")
    assert re.findall(r'href="([^"]+)"', top) == expected
    more = between(html, 'class="in-more__grid"', "</ul>")
    assert re.findall(r'href="([^"]+)"', more) == [*expected, "/shop/"]
    assert '<a class="in-more__shop surface-navy" href="/shop/"><b>Shop furniture</b>' in more


@pytest.mark.django_db
@pytest.mark.parametrize("slug", ROOMS)
def test_photos_open_the_product_photo_viewer(client, slug):
    whole = client.get(f"{HUB}{slug}/").content.decode()
    photos = interiors.room_by_slug(slug)["photos"]
    opens = re.findall(r'<button class="in-photo" type="button" data-viewer-open="(\d+)"', whole)
    assert opens == [str(number) for number in range(len(photos))]
    assert whole.count("data-viewer-picture") == len(photos)
    assert whole.count('<dialog class="viewer" id="viewer"') == 1
    # One line for each picture on phones.
    assert between(whole, "data-photo-lines", "</div>").count("<i") == len(photos)
    for _, alt in photos:
        assert f"full screen: {alt}" in whole
    scripts = [whole.index(f"js/{name}.js") for name in ("motion", "rail", "product", "interiors")]
    assert scripts == sorted(scripts)
    assert "css/product.css" in whole


@pytest.mark.django_db
def test_no_viewer_without_photos(client, settings):
    settings.SHOW_SAMPLE_CONTENT = False
    for path in PATHS:
        whole = client.get(path).content.decode()
        assert "data-viewer" not in whole and "js/product.js" not in whole


@pytest.mark.django_db
def test_sections_without_the_clients_content_are_hidden(client):
    assert "How it works" not in get(client, HUB)
    html = get(client, f"{HUB}kitchen/")
    assert 'id="details-title"' not in html and 'id="video-title"' not in html


@pytest.mark.django_db
def test_process_details_and_video_show_once_supplied(client, monkeypatch):
    monkeypatch.setitem(interiors.HUB, "process", [{"title": "Step A", "text": "Text <b>"}])
    html = get(client, HUB)
    assert "How it works" in html and "<h3>Step A</h3><p>Text &lt;b&gt;</p>" in html
    kitchen = interiors.room_by_slug("kitchen")
    monkeypatch.setitem(kitchen, "details", ["One."])
    monkeypatch.setitem(kitchen, "video_url", "https://youtu.be/abcdefghijk")
    html = get(client, f"{HUB}kitchen/")
    assert 'id="details-title">About QNC kitchens</h2>' in html and "<p>One.</p>" in html
    # Loaded only when pressed: a link, and no player in the page (CON-03).
    assert "<iframe" not in html and 'href="https://youtu.be/abcdefghijk"' in html
    assert 'data-video="https://www.youtube-nocookie.com/embed/abcdefghijk?autoplay=1"' in html


@pytest.mark.parametrize(
    ("url", "embed"),
    [
        (
            "https://www.youtube.com/watch?v=abcdefghijk&t=3",
            "https://www.youtube-nocookie.com/embed/abcdefghijk?autoplay=1",
        ),
        ("https://vimeo.com/123456", "https://player.vimeo.com/video/123456?autoplay=1"),
        ("https://example.com/watch?v=abcdefghijk", None),
        ("javascript:alert(1)", None),
        ("", None),
    ],
)
def test_only_youtube_and_vimeo_videos(url, embed):
    found = interiors.video(url)
    assert (found and found["embed"]) == embed


# ---------- Planner links ----------


@pytest.mark.django_db
def test_planner_off_goes_to_the_enquiry(client):
    for path in PATHS:
        html = get(client, path)
        plan = between(html, 'id="plan"')
        assert "Opening soon" in plan and 'href="#enquiry">Plan your room with us' in plan, path
        assert "Start with a room" not in plan
        # Nothing promises the planner while it is off.
        assert "/planner/" not in html and "estimate first" not in html, path
        assert "in 3D first" not in html, path


@pytest.mark.django_db
def test_planner_on_opens_the_right_room(client, settings):
    settings.PLANNER_ENABLED = True
    html = get(client, HUB)
    chips = re.findall(r'<a href="([^"]+)">', between(html, 'class="in-chips"', "</ul>"))
    assert chips == [f"/planner/?room={key}" for _, key in ROOMS.values()]
    nouns = ["kitchen", "bedroom", "dining room", "living room"]
    for noun, (slug, (_, key)) in zip(nouns, ROOMS.items(), strict=True):
        assert f'href="/planner/?room={key}">Plan a {noun} in 3D</a>' in html
        page = get(client, f"{HUB}{slug}/")
        assert f'href="/planner/?room={key}">Start a {noun} plan' in page, slug
        assert f"Plan your {noun} in 3D</h2>" in page
        assert "Opening soon" not in page


@pytest.mark.django_db
@pytest.mark.parametrize("enabled", [True, False])
def test_the_3d_room_and_its_sample_estimate(client, settings, enabled):
    settings.PLANNER_ENABLED = enabled
    for path in PATHS:
        stage = between(get(client, path), "data-stage>")
        rooms = re.findall(r'src="[^"]*(room-\d)\.webp"', stage)
        assert rooms == ["room-1", "room-2", "room-3", "room-4"], path
        assert "<h3>Sample estimate</h3>" in stage
        assert "₹14,310" in stage and "₹93,810" in stage
    settings.SHOW_SAMPLE_CONTENT = False
    for path in PATHS:
        plan = between(get(client, path), 'id="plan"')
        assert "₹" not in plan and "data-stage" not in plan and "<img" not in plan, path


# ---------- Sample pictures ----------


@pytest.mark.django_db
def test_sample_pictures_are_labelled(client, fill):
    fill(**ADDRESS)
    label = '<span class="in-sample">Sample picture</span>'
    html = get(client, HUB)
    assert html.count(label) == 6  # the banner, the four rooms and the showroom
    for slug in ROOMS:
        html = get(client, f"{HUB}{slug}/")
        assert html.count(label) == 1
        assert "Sample pictures until QNC's own projects are added." in html.replace("&#x27;", "'")
    for path in PATHS:
        html = get(client, path)
        assert html.count('fetchpriority="high"') == 1, path
        for tag in re.findall(r'<img class="pic[^>]*>', html):
            assert all(f"{name}=" in tag for name in ("width", "height", "srcset", "sizes", "alt"))


@pytest.mark.django_db
def test_no_sample_pictures_or_words_with_sample_content_off(client, settings):
    settings.SHOW_SAMPLE_CONTENT = False
    for path in PATHS:
        html = get(client, path)
        assert "images/sample/" not in html and "Sample" not in html, path
        assert 'id="photos-title"' not in html
        assert "in-hero--plain" in html or "in-room--plain" in html


def test_the_new_sample_pictures_match_their_sizes():
    from PIL import Image

    from core.home_sample import PICTURES

    for name in [name for room in interiors.ROOMS for name, _ in room["photos"]] + [
        interiors.HUB["picture"],
        interiors.HUB["phone_picture"],
    ]:
        width, height, smaller = PICTURES[name]
        path = STATIC / "images" / "sample" / name
        with Image.open(path) as image:
            assert image.size == (width, height), name
        for size in smaller:
            with Image.open(path.with_name(f"{path.stem}-{size}{path.suffix}")) as image:
                assert image.width == size


# ---------- The form ----------


@pytest.mark.django_db
def test_fields_in_order_and_which_are_required(client):
    form = EnquiryForm()
    names = ["room", "name", "phone", "area", "email", "message", "consent", "website"]
    assert list(form.fields) == names
    required = {name for name, field in form.fields.items() if field.required}
    assert required == {"name", "phone", "consent"}
    html = get(client, HUB)
    places = [html.index(f'name="{name}"') for name in names]
    assert places == sorted(places)
    assert CONSENT == "I agree that QNC Interior may contact me about this enquiry."
    assert CONSENT in html and CONSENT_HELP in html
    assert "checked" not in re.search(r'<input[^>]*name="consent"[^>]*>', html).group(0)
    assert 'method="post"' in html and "csrfmiddlewaretoken" in html


@pytest.mark.django_db
@pytest.mark.parametrize("slug", ROOMS)
def test_the_room_is_already_chosen(client, slug):
    def chosen(html):
        tiles = re.findall(r'<input type="radio" name="room"[^>]*value="([^"]+)"( checked)?>', html)
        assert [value for value, _ in tiles] == [key for _, key in ROOMS.values()]
        return [value for value, checked in tiles if checked]

    assert chosen(get(client, f"{HUB}{slug}/")) == [ROOMS[slug][1]]
    assert chosen(get(client, HUB)) == []
    # What the visitor chose stays after a mistake.
    response = send(client, f"{HUB}{slug}/", name="", room="dining")
    assert chosen(response.content.decode()) == ["dining"]


@pytest.mark.django_db
def test_the_mobile_box_and_optional_labels(client):
    html = get(client, HUB)
    assert '<span class="in-field__prefix" aria-hidden="true">+91</span>' in html
    for label in ("City or area", "Email", "Room size, what you need, or a question"):
        assert f"{label} <i>(optional)</i></label>" in html
    assert "<legend>Which room? <span>Optional</span></legend>" in html


@pytest.mark.parametrize("written", ["98765 43210", "098765-43210", "+91 98765 43210"])
def test_phone_is_stored_with_91(written):
    form = EnquiryForm({**GOOD, "phone": written})
    assert form.is_valid() and form.cleaned_data["phone"] == "+919876543210"


@pytest.mark.django_db
def test_required_fields_and_bad_values(client):
    found = errors(client.post(HUB, {}))
    assert found == {
        "name": ["Enter your name."],
        "phone": ["Enter a 10-digit mobile number, for example 98765 43210."],
        "consent": ["Tick the box so we can contact you about this enquiry."],
    }
    assert set(errors(send(client, phone="12345"))) == {"phone"}
    assert set(errors(send(client, email="asha@"))) == {"email"}
    assert set(errors(send(client, room="garage"))) == {"room"}


@pytest.mark.parametrize(("field", "limit"), [("message", 1000), ("area", 80)])
def test_optional_text_and_its_limit(field, limit):
    assert EnquiryForm(GOOD).is_valid()
    assert EnquiryForm({**GOOD, field: "x" * limit}).is_valid()
    assert set(EnquiryForm({**GOOD, field: "x" * (limit + 1)}).errors) == {field}
    assert EnquiryForm()[field].field.widget.attrs["maxlength"] == str(limit)


def test_a_line_break_counts_once():
    assert EnquiryForm({**GOOD, "message": "x" * 998 + "\r\ny"}).is_valid()


@pytest.mark.django_db
def test_errors_keep_what_was_typed_and_are_linked_to_the_field(client):
    response = send(client, phone="12345", area="Kochi <b>", message="My room")
    html = main(response.content.decode())
    assert 'value="Kochi &lt;b&gt;"' in html and "My room</textarea>" in html
    error = '<p class="in-error" id="id_phone_error">Enter a 10-digit mobile number'
    assert error in html and html.count('class="in-error" id="id_name_error"></p>') == 1
    tag = re.search(r'<input[^>]*name="phone"[^>]*>', html).group(0)
    assert 'aria-invalid="true"' in tag and "id_phone_error" in tag
    assert NOT_SENT not in html


@pytest.mark.django_db
@pytest.mark.parametrize("path", PATHS)
def test_sample_mode_says_it_was_not_sent_once(client, path):
    response = send(client, path)
    assert response.status_code == 302 and response["Location"] == f"{path}#enquiry"
    html = get(client, path)
    assert NOT_SENT in html and "<form" not in html
    assert "Thank you. We have your enquiry." in html and 'class="in-sent__tick"' in html
    assert f'href="{path}?again=1#enquiry">Send another enquiry</a>' in html
    again = get(client, f"{path}?again=1")
    assert NOT_SENT not in again and "data-enquiry-form" in again


@pytest.mark.django_db
def test_sample_mode_saves_and_sends_nothing(client, caplog):
    send(client, email="asha@example.com", message="Private words", area="Aluva")
    assert mail.outbox == []
    kept = json.dumps(dict(client.session.items())) + caplog.text
    for private in ("Asha", "98765", "asha@example.com", "Private words", "Aluva"):
        assert private not in kept


@pytest.mark.django_db
def test_csrf_is_needed():
    assert send(Client(enforce_csrf_checks=True)).status_code == 403


# ---------- Without sample content (until S2) ----------


@pytest.mark.django_db
def test_contact_details_instead_of_the_form(client, settings, fill):
    settings.SHOW_SAMPLE_CONTENT = False
    fill(phone="+914840000000", whatsapp_number="+91 94000 00000")
    for path in PATHS:
        html = get(client, path)
        enquiry = html[html.index('id="enquiry"') :]
        enquiry = enquiry[: enquiry.index("</section>")]
        assert "Talk to us about your room" in enquiry and "<form" not in enquiry
        assert 'href="tel:' in enquiry and "https://wa.me/" in enquiry
        assert 'href="/contact/"' in enquiry
        assert "Leave your name" not in enquiry and "data-enquiry-bar" not in html
    response = send(client)
    assert response.status_code == 302 and response["Location"] == f"{HUB}#enquiry"
    assert NOT_SENT not in get(client, HUB)


@pytest.mark.django_db
@pytest.mark.parametrize("samples", [True, False])
def test_blank_contact_details_are_hidden(client, settings, samples):
    settings.SHOW_SAMPLE_CONTENT = samples
    SiteSettings.load()
    for path in PATHS:
        whole = client.get(path).content.decode()
        html = whole[whole.index("<main") :]
        assert "tel:" not in html and "wa.me" not in html and "in-ways" not in html
        assert "message us on WhatsApp" not in html and "showroom" not in html.split("<footer")[0]
    assert samples or 'href="/contact/"' in html


@pytest.mark.django_db
def test_side_panel_ways_and_their_links(client, fill):
    fill(phone="+914840000000", whatsapp_number="+91 94000 00000", **ADDRESS)
    for path in PATHS:
        ways = between(get(client, path), 'class="in-ways"', "</ul>")
        links = re.findall(r'href="([^"]+)"', ways)
        showroom = "#visit" if path == HUB else f"{HUB}#visit"
        assert links == ["https://wa.me/919400000000", "tel:+914840000000", showroom]
    assert 'id="visit"' in get(client, HUB)


# ---------- The phone's bar ----------


@pytest.mark.django_db
def test_phone_bar_only_with_the_form(client, settings, fill):
    fill(whatsapp_number="+91 94000 00000")
    whole = client.get(HUB).content.decode()
    bar = between(whole, 'class="in-bar"', "</div>")
    assert "hidden data-enquiry-bar" in bar  # until interiors.js shows it
    assert 'href="#enquiry">Send an enquiry</a>' in bar and "https://wa.me/" in bar
    send(client)
    assert "data-enquiry-bar" not in client.get(HUB).content.decode()  # thank-you: no form
    settings.SHOW_SAMPLE_CONTENT = False
    assert "data-enquiry-bar" not in client.get(HUB).content.decode()


# ---------- Spam ----------


@pytest.mark.django_db
def test_the_honeypot(client):
    html = get(client, HUB)
    trap = html[html.index('class="in-trap"') :]
    assert trap.startswith('class="in-trap" aria-hidden="true"')
    tag = re.search(r'<input[^>]*name="website"[^>]*>', html).group(0)
    assert 'tabindex="-1"' in tag and 'autocomplete="off"' in tag
    # A bot gets the usual answer, even with nothing else right, and isn't counted.
    for _ in range(ratelimit.ENQUIRY_PHONE.tries + 1):
        assert client.post(HUB, {"website": "http://spam.example"}).status_code == 302
    assert send(client).status_code == 302


def test_limits():
    assert (ratelimit.ENQUIRY_PHONE.tries, ratelimit.ENQUIRY_PHONE.seconds) == (5, 3600)
    assert (ratelimit.ENQUIRY_IP.tries, ratelimit.ENQUIRY_IP.seconds) == (20, 3600)


@pytest.mark.django_db
def test_five_an_hour_from_one_number(client):
    for number in range(5):
        assert send(client, REMOTE_ADDR=f"10.0.0.{number}").status_code == 302
    # The same number written another way, from another page.
    response = send(client, f"{HUB}kitchen/", phone="+91 98765-43210", message="Kept")
    assert "Too many enquiries" in errors(response)["__all__"][0]
    assert "Kept</textarea>" in response.content.decode()
    assert send(client, phone="98765 43211").status_code == 302


@pytest.mark.django_db
def test_twenty_an_hour_from_one_address(client):
    for number in range(20):
        assert send(client, phone=f"98765432{number:02}").status_code == 302
    assert "__all__" in errors(send(client, phone="9876543299"))
    other = client.post(HUB, {**GOOD, "phone": "9876543299"}, REMOTE_ADDR="10.9.9.9")
    assert other.status_code == 302


@pytest.mark.django_db
def test_mistakes_do_not_count(client):
    for _ in range(6):
        errors(send(client, name=""))
    assert send(client).status_code == 302


# ---------- Words, structure and links ----------


@pytest.mark.django_db
@pytest.mark.parametrize("samples", [True, False])
def test_no_invented_claims(client, settings, samples):
    settings.SHOW_SAMPLE_CONTENT = samples
    for path in PATHS:
        html = re.sub(r'<div class="in-estimate">.*?</dl>', "", get(client, path), flags=re.S)
        text = re.sub(r"<[^>]+>", " ", html)
        for claim in (
            r"₹",
            r"\b(years?|days?|weeks?|months?|24 hours)\b",
            r"\b(award|warranty|guarantee|certified|expert|trusted|best|leading)",
            r"\b(free|installation|turnkey|modular)\b",
            r"\b\d+\+? (projects|homes|customers|clients)",
        ):
            assert not re.search(claim, text, flags=re.I), (path, claim)


@pytest.mark.django_db
@pytest.mark.parametrize("path", PATHS)
def test_ids_labels_and_links(client, path):
    whole = client.get(path).content.decode()
    repeated = [i for i, n in Counter(re.findall(r'\bid="([^"]+)"', whole)).items() if n > 1]
    assert repeated == []
    parse(whole)
    html = main(whole)
    for field in re.findall(r'<(?:input|select|textarea)\b[^>]*\bid="([^"]+)"', html):
        assert f'for="{field}"' in html
    for section in re.findall(r'aria-labelledby="([^"]+)"', html):
        assert f'id="{section}"' in html
    for link in set(re.findall(r'<a [^>]*href="(/[^"#?]*)', html)):
        assert client.get(link).status_code == 200, link


@pytest.mark.django_db
def test_seo(client):
    whole = client.get(f"{HUB}kitchen/?x=1").content.decode()
    assert "<title>Kitchen | Home interior | QNC Interior</title>" in whole
    assert '<link rel="canonical" href="http://testserver/home-interior/kitchen/">' in whole
    block = re.search(r'<script type="application/ld\+json">(.*?)</script>', whole).group(1)
    assert [item["name"] for item in json.loads(block)["itemListElement"]] == [
        "Home",
        "Home interior",
        "Kitchen",
    ]


# ---------- Styles, script and the static preview ----------


def test_styles():
    rules = css()
    fields = between(rules, ".in-field :is(input, textarea) {", "}")
    assert "font-size: 1rem;" in fields and "height: 3.625rem;" in fields
    assert not re.search(r"border-radius: (?!0;)", rules)  # square corners
    assert not re.search(r"#[0-9A-Fa-f]{3,6}\b", rules)  # colours only from tokens.css
    phones = [
        body for media, _, body in css_rules(rules) if not any("min-width" in m for m in media)
    ]
    assert not any("100vw" in body for body in phones)
    assert rules.count("scroll-snap-type: x mandatory") == 2  # the room bar and the photos
    # Touch targets of their own.
    for name in (".in-link", ".in-room__others a", ".in-bar-rooms a", ".in-tile"):
        assert "min-height: var(--tap-size)" in between(rules, f"\n{name} {{", "}"), name


def test_banner_text_can_be_read_over_any_picture():
    """The shade behind the banner's text, over a white picture, against the lighter text."""

    def luminance(rgb):
        parts = [c / 255 for c in rgb]
        parts = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts]
        return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]

    rules = css()
    shades = re.findall(
        r"rgb\(26 46 66 / ([\d.]+)\) (?:0|46%|calc\(100% - var\(--in-clear\)\)|"
        r"var\(--in-text-end\))(?=[,)])",
        rules,
    )
    assert len(shades) == 5
    alpha = min(float(shade) for shade in shades)
    behind = [255 - (255 - deep) * alpha for deep in (0x1A, 0x2E, 0x42)]
    text = luminance((0xDB, 0xE3, 0xEA))  # --color-navy-link
    assert (text + 0.05) / (luminance(behind) + 0.05) >= 4.5


def test_motion_only_with_javascript_and_when_allowed():
    moving = 0
    for media, selector, body in css_rules(css()):
        if re.search(r"opacity: 0;|animation: in-", body) and not re.search(
            r"input|\.in-tile__tick", selector
        ):
            moving += 1
            assert any("prefers-reduced-motion: no-preference" in m for m in media), selector
            assert selector.startswith((".js ", ".motion ")), selector
    assert moving >= 8


def test_script_uses_the_shared_motion():
    script = (STATIC / "js" / "interiors.js").read_text(encoding="utf-8")
    assert "window.QNCMotion" in script and "motion.ok" in script and "motion.fail" in script


def test_script_checks_the_form_like_the_server():
    script = (STATIC / "js" / "interiors.js").read_text(encoding="utf-8")
    assert "first.focus()" in script and "data-required" in script
    # The wording comes from the page, so it can't differ from content/forms.py.
    assert "Enter your name" not in script and "10-digit" not in script
    assert "website" not in script  # the honeypot is the server's


@pytest.mark.django_db
def test_the_pages_preview_replaces_the_form(client):
    finish = load_script("build_pages").finish
    html = finish(client.get(HUB).content.decode(), "/QNC-ECOM-WEB/", HUB)
    assert "data-enquiry-form" not in html
    assert "The enquiry form works on the full site." in html
