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
    fill(address_line1="12 Market Road", city="Kochi", pincode="682001")
    html = get(client, HUB)
    ids = ["page-title", "rooms-title", "plan-title", "enquiry-title", "showroom-title"]
    places = [html.index(f'id="{name}"') for name in [*ids, "interior-help"]]
    assert places == sorted(places)
    cards = re.findall(r'<a class="in-card" href="([^"]+)">', html)
    assert cards == [f"{HUB}{slug}/" for slug in ROOMS]


@pytest.mark.django_db
@pytest.mark.parametrize("slug", ROOMS)
def test_room_sections_in_order(client, slug):
    html = get(client, f"{HUB}{slug}/")
    ids = ["page-title", "photos-title", "plan-title", "enquiry-title", "others-title"]
    places = [html.index(f'id="{name}"') for name in ids]
    assert places == sorted(places)
    assert f'<h1 id="page-title">{ROOMS[slug][0]}</h1>' in html
    others = re.findall(r'<a class="in-card" href="([^"]+)">', html)
    assert others == [f"{HUB}{other}/" for other in ROOMS if other != slug]
    assert 'href="/shop/">Shop all furniture</a>' in html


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
    assert "<p>One.</p>" in html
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
        plan = html[html.index('class="in-plan ') : html.index('id="enquiry"')]
        assert "Opening soon" in plan and 'href="#enquiry"' in plan, path
        assert "/planner/" not in html, path


@pytest.mark.django_db
def test_planner_on_opens_the_right_room(client, settings):
    settings.PLANNER_ENABLED = True
    assert 'href="/planner/">Start designing</a>' in get(client, HUB)
    for slug, (_, key) in ROOMS.items():
        html = get(client, f"{HUB}{slug}/")
        assert f'href="/planner/?room={key}">Start designing</a>' in html, slug
        assert "Opening soon" not in html


# ---------- Sample pictures ----------


@pytest.mark.django_db
def test_every_sample_picture_is_labelled(client, fill):
    fill(address_line1="12 Market Road", city="Kochi", pincode="682001")
    for path in PATHS:
        html = get(client, path)
        pictures = html.count('<img class="pic"')
        assert pictures >= 6 and pictures == html.count('<span class="in-sample"'), path
        for tag in re.findall(r'<img class="pic"[^>]*>', html):
            assert all(f"{name}=" in tag for name in ("width", "height", "srcset", "sizes", "alt"))
        assert html.count('fetchpriority="high"') == 1, path


@pytest.mark.django_db
def test_no_sample_pictures_or_words_with_sample_content_off(client, settings):
    settings.SHOW_SAMPLE_CONTENT = False
    for path in PATHS:
        html = get(client, path)
        assert "images/sample/" not in html and "Sample" not in html, path
        assert 'id="photos-title"' not in html
    assert get(client, HUB).count("in-card--plain") == 4


# ---------- The form ----------


@pytest.mark.django_db
def test_fields_in_order_and_which_are_required(client):
    form = EnquiryForm()
    names = ["name", "phone", "area", "email", "room", "message", "consent", "website"]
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
    html = get(client, f"{HUB}{slug}/")
    assert f'<option value="{ROOMS[slug][1]}" selected>{ROOMS[slug][0]}</option>' in html
    assert '<option value="" selected>Not sure yet</option>' in get(client, HUB)


@pytest.mark.parametrize("written", ["98765 43210", "098765-43210", "+91 98765 43210"])
def test_phone_is_stored_with_91(written):
    form = EnquiryForm({**GOOD, "phone": written})
    assert form.is_valid() and form.cleaned_data["phone"] == "+919876543210"


@pytest.mark.django_db
def test_required_fields_and_bad_values(client):
    found = errors(client.post(HUB, {}))
    assert found == {
        "name": ["Enter your name."],
        "phone": ["Enter a mobile number."],
        "consent": ["Tick the box so we may contact you."],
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
    assert 'role="alert"' in html and "Please check the marked fields." in html
    tag = re.search(r'<input[^>]*name="phone"[^>]*>', html).group(0)
    assert 'aria-invalid="true"' in tag and "id_phone_error" in tag
    assert NOT_SENT not in html


@pytest.mark.django_db
@pytest.mark.parametrize("path", PATHS)
def test_sample_mode_says_it_was_not_sent_once(client, path):
    response = send(client, path)
    assert response.status_code == 302 and response["Location"] == f"{path}#enquiry"
    html = get(client, path)
    assert NOT_SENT in html and "<form" not in html[html.index('id="enquiry"') :]
    assert "thank you" not in html.lower()
    assert NOT_SENT not in get(client, path)  # once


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
    response = send(client)
    assert response.status_code == 302 and response["Location"] == f"{HUB}#enquiry"
    assert NOT_SENT not in get(client, HUB)


@pytest.mark.django_db
def test_blank_contact_details_are_hidden(client):
    SiteSettings.load()
    html = get(client, HUB)
    assert "tel:" not in html and "wa.me" not in html and 'href="/contact/"' in html


# ---------- Spam ----------


@pytest.mark.django_db
def test_the_honeypot(client):
    html = get(client, HUB)
    trap = html[html.index('class="in-enquiry__trap"') :]
    assert trap.startswith('class="in-enquiry__trap" aria-hidden="true"')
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
        text = re.sub(r"<[^>]+>", " ", get(client, path))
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
        assert f'<label class="field__label" for="{field}"' in html or f'for="{field}"' in html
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
    assert ".in-enquiry__form .field :is(input, select, textarea) { font-size: 1rem; }" in rules
    assert "border-radius" not in rules  # square corners
    assert not re.search(r"#[0-9A-Fa-f]{3,6}\b", rules)  # colours only from tokens.css
    phones = rules.split("@media (min-width: 56.3125em)")[0]
    assert "100vw" not in phones
    assert "scroll-snap-type: x mandatory" in rules


def test_script_uses_the_shared_motion_only():
    script = (STATIC / "js" / "interiors.js").read_text(encoding="utf-8")
    assert "window.QNCMotion" in script and "motion.ok" in script and "motion.fail" in script
    assert "IntersectionObserver" not in script


@pytest.mark.django_db
def test_the_pages_preview_replaces_the_form(client):
    finish = load_script("build_pages").finish
    html = finish(client.get(HUB).content.decode(), "/QNC-ECOM-WEB/", HUB)
    assert "data-enquiry-form" not in html
    assert "The enquiry form works on the full site." in html
