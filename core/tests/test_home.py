"""The home page (S1, approved design): sections with and without data, the banner, the
pictures, the 3D block, the help section, links and content rules."""

import re
from collections import Counter
from pathlib import Path

import pytest
from django.conf import settings as django_settings

from core import home_sample
from core.tests.test_ui import fill_settings, parse

SECTIONS = {
    # Content key: text that only that section renders.
    "slides": '<section class="hero"',
    "ranges": 'id="home-ranges"',
    "products": 'id="home-products"',
    "offer": 'id="home-offer"',
    "rooms": 'id="home-interior"',
}
EMPTY = {"slides": [], "ranges": [], "products": [], "offer": None, "planner": None, "rooms": []}


def content_without(*keys):
    content = home_sample.get_home_content()
    for key in keys:
        content[key] = EMPTY[key]
    return content


def one_slide():
    content = home_sample.get_home_content()
    content["slides"] = content["slides"][:1]
    return content


@pytest.fixture
def use_content(monkeypatch):
    def apply(content):
        monkeypatch.setattr(home_sample, "get_home_content", lambda: content)

    return apply


def get_home(client, query=""):
    response = client.get("/" + query)
    assert response.status_code == 200
    return response.content.decode()


def main_of(html):
    """The page's <main>: the header's mega menu has pictures of its own."""
    return html[html.index("<main") : html.index("</main>")]


def section(html, marker):
    """The HTML of the <section> that contains marker."""
    start = html.rindex("<section", 0, html.index(marker) + len("<section"))
    return html[start : html.index("</section>", start)]


# ---------- Head and structure ----------


@pytest.mark.django_db
def test_one_h1_title_and_meta_description(client):
    html = get_home(client)
    assert html.count("<h1") == 1
    # The banner's first title is the page's h1.
    assert '<h1 class="hero__title">Furniture and interiors for the whole home</h1>' in html
    assert "<title>QNC Interior | Furniture and home interiors</title>" in html
    assert re.search(r'<meta name="description" content="[^"]{40,160}">', html)


@pytest.mark.django_db
def test_without_a_banner_the_h1_is_still_there(client, use_content):
    use_content(content_without("slides"))
    html = get_home(client)
    assert html.count("<h1") == 1
    assert '<h1 class="visually-hidden">QNC Interior: furniture and home interiors</h1>' in html


@pytest.mark.django_db
def test_sections_in_order(client, settings):
    settings.PLANNER_ENABLED = True
    html = get_home(client)
    markers = [*SECTIONS.values(), 'id="home-help"']
    markers.insert(markers.index('id="home-interior"'), 'id="design-3d"')
    positions = [html.index(marker) for marker in markers]
    assert positions == sorted(positions)


@pytest.mark.django_db
def test_ids_are_unique(client, settings):
    settings.PLANNER_ENABLED = True
    page = parse(get_home(client))
    assert [name for name, count in Counter(page.ids).items() if count > 1] == []
    assert set(page.labelled_by) <= set(page.ids)


# ---------- Sections with and without data ----------


@pytest.mark.django_db
def test_sample_content_fills_every_section(client, settings):
    settings.PLANNER_ENABLED = True
    html = get_home(client)
    for marker in SECTIONS.values():
        assert marker in html
    assert len(re.findall(r'<div class="hero__slide hero__slide--', html)) == 3
    assert html.count('<a class="tile"') == 5 + 4
    assert html.count('<article class="product-card">') == 8
    for name in ["Sofas", "Steel furniture", "Wooden furniture", "Kids", "Accessories"]:
        assert f'<span class="tile__tag">{name}</span>' in html
    for room in ["Kitchen", "Bedroom", "Dining", "Living room"]:
        assert f'<span class="tile__tag">{room}</span>' in html


@pytest.mark.django_db
@pytest.mark.parametrize("key", SECTIONS)
def test_a_section_with_no_data_disappears(client, use_content, settings, key):
    settings.PLANNER_ENABLED = True
    use_content(content_without(key))
    html = get_home(client)
    assert SECTIONS[key] not in html
    for other, marker in SECTIONS.items():
        if other != key:
            assert marker in html


@pytest.mark.django_db
def test_page_with_no_data_at_all(client, use_content, settings):
    settings.PLANNER_ENABLED = True
    use_content(content_without(*SECTIONS, "planner"))
    html = get_home(client)
    for marker in SECTIONS.values():
        assert marker not in html
    assert "slider.js" not in html
    assert "/static/images/sample/" not in main_of(html)
    assert html.count("<h1") == 1
    # Two sections always show: the 3D section (its steps, without the picture and estimate)
    # and the help section.
    plan = section(html, 'id="design-3d"')
    assert "Enter your room size" in plan and "plan__stage" not in plan
    assert 'id="home-help"' in html


# ---------- Banner ----------


def slide_tags(html):
    return re.findall(r'<div class="hero__slide [^>]*>', html)


@pytest.mark.django_db
def test_one_banner_is_plain_with_no_controls_or_dragging(client, use_content):
    use_content(one_slide())
    html = get_home(client)
    assert (
        "Order sofas, steel and wooden furniture online, or plan a complete room with us." in html
    )
    assert '<a class="btn btn--primary" href="/shop/">Shop all furniture</a>' in html
    assert len(slide_tags(html)) == 1
    # The review slider has its own controls and live region: leave it out here.
    html = html.replace(section(html, 'id="home-reviews"'), "")
    for slider_only in (
        "data-slider",  # data-slider, -controls, -say and the buttons' hooks
        "data-slide ",
        "aria-roledescription",  # One banner is not a carousel.
        " of 1",
        "hero__controls",
        "aria-live",
        "slider.js",
    ):
        assert slider_only not in html.replace("data-slider-track", ""), slider_only


@pytest.mark.django_db
def test_three_slides_from_the_sample_content(client):
    html = get_home(client)
    hero = section(html, '<section class="hero"')
    tags = slide_tags(hero)
    assert [re.search(r"hero__slide--(\w+)", t).group(1) for t in tags] == [
        "navy",
        "amber",
        "light",
    ]
    # Slide 1 is on and rises in; without JavaScript it is the only one that shows.
    assert "is-on is-entering" in tags[0]
    assert all("is-on" not in t for t in tags[1:])
    assert [re.search(r'aria-label="([^"]+)"', t).group(1) for t in tags] == [
        "1 of 3",
        "2 of 3",
        "3 of 3",
    ]
    assert all('role="group" aria-roledescription="slide"' in t for t in tags)
    assert 'aria-roledescription="carousel" data-slider' in hero
    # One h1 (slide 1); the others are h2.
    assert html.count("<h1") == 1
    assert '<h1 class="hero__title">Furniture and interiors for the whole home</h1>' in hero
    assert '<h2 class="hero__title">Steel almirahs for every room</h2>' in hero
    assert '<h2 class="hero__title">Kitchens planned to fit your home</h2>' in hero
    # Buttons: amber on navy, navy on the amber and light slides.
    assert '<a class="btn btn--primary" href="/shop/">Shop all furniture</a>' in hero
    assert '<a class="btn btn--dark" href="/shop/steel/">See steel furniture</a>' in hero
    assert '<a class="btn btn--dark" href="/home-interior/">See home interior</a>' in hero
    assert '<script src="/static/js/slider.js" defer></script>' in html


@pytest.mark.django_db
def test_slider_controls(client):
    hero = section(get_home(client), '<section class="hero"')
    # Hidden until slider.js runs, so without JavaScript there are no controls.
    assert '<div class="hero__controls" data-slider-controls hidden>' in hero
    marks = re.findall(r'<li class="hero__mark[^"]*">(.*?)</li>', hero)
    assert len(marks) == 3
    names = ("Living", "Steel", "Kitchens")
    for number, name, mark in zip(("01", "02", "03"), names, marks, strict=True):
        assert f'aria-label="Slide {int(number)}: {name}"' in mark
        assert f"<b>{number}</b><span>{name}</span><i></i>" in mark
        assert '<button type="button"' in mark
    assert '<li class="hero__mark is-now">' in hero
    for label in ("Pause slides", "Previous slide", "Next slide"):
        assert f'aria-label="{label}"' in hero
    # Screen readers hear only changes the visitor makes (slider.js fills this).
    assert '<p class="visually-hidden" aria-live="polite" data-slider-say></p>' in hero


@pytest.mark.django_db
def test_banner_uses_tall_pictures_below_600_px(client):
    hero = section(get_home(client), '<section class="hero"')
    sources = re.findall(r"<source [^>]*>", hero)
    assert len(sources) == 3
    for number, source in enumerate(sources, start=1):
        assert 'media="(max-width: 37.4375em)"' in source
        assert f"slide-{number}-tall-450.jpg 450w" in source
        assert f"slide-{number}-tall.jpg 900w" in source
    for number in (1, 2, 3):
        assert f"slide-{number}-800.jpg 800w" in hero and f"slide-{number}.jpg 2200w" in hero
    assert "hero-phone" not in hero


def test_slide_content_in_home_sample():
    slides = home_sample.SLIDES
    assert [s["name"] for s in slides] == ["Living", "Steel", "Kitchens"]
    assert [s["url_name"] for s in slides] == [
        ("catalog:shop", []),
        ("catalog:category", ["steel"]),
        ("content:home_interior", []),
    ]
    for slide in slides:
        assert set(slide) == {
            "title", "text", "button", "url_name", "theme", "name", "wide", "tall", "alt",
        }  # fmt: skip
        assert slide["alt"]


def test_old_banner_pictures_are_gone():
    sample = Path(django_settings.BASE_DIR) / "static" / "images" / "sample"
    assert not list(sample.glob("hero*"))
    assert "hero" not in "".join(home_sample.PICTURES)
    assert (sample / "living.jpg").exists()  # The Interiors living room stays.


# ---------- Pictures ----------


def img_tags(html):
    return re.findall(r"<img [^>]*>", html)


@pytest.mark.django_db
def test_banner_picture_loads_first_and_the_rest_lazily(client, settings):
    settings.PLANNER_ENABLED = True
    images = img_tags(main_of(get_home(client)))
    pictures = [tag for tag in images if "/static/images/sample/" in tag]
    assert 'fetchpriority="high"' in pictures[0] and "slide-1.jpg" in pictures[0]
    assert "loading=" not in pictures[0]
    # Slides 2 and 3 are lazy; slider.js loads them once the page has loaded.
    assert "slide-2.jpg" in pictures[1] and "slide-3.jpg" in pictures[2]
    assert sum('fetchpriority="high"' in tag for tag in images) == 1
    for tag in pictures[1:]:
        assert 'loading="lazy"' in tag, tag


@pytest.mark.django_db
def test_every_picture_has_a_size_and_a_srcset(client, settings):
    settings.PLANNER_ENABLED = True
    page = main_of(get_home(client))
    # The 3D section's <template> holds the earlier rooms and the room's measurements; they
    # are checked below and in test_motion.py.
    template = re.search(r"<template data-plan-rooms>(.*?)</template>", page, re.S).group(1)
    html = page.replace(template, "")
    for tag in re.findall(r"<(?:img|svg|source) [^>]*>", html):
        if "aria-hidden" in tag and tag.startswith("<svg"):
            # Icons; the review stars are 20 px.
            size = '"20" height="20"' if "reviews__star" in tag else '"24" height="24"'
            assert f"width={size}" in tag
            continue
        assert re.search(r'width="\d+"', tag) and re.search(r'height="\d+"', tag), tag
    pictures = [tag for tag in img_tags(html) if "/static/images/sample/" in tag]
    # 3 banner slides, 5 ranges, 8 products, offer, 3D room, 4 rooms.
    assert len(pictures) == 3 + 5 + 8 + 1 + 1 + 4
    rooms = img_tags(template)
    assert len(rooms) == 3
    for tag in pictures + rooms:
        assert re.search(r'width="\d+"', tag) and re.search(r'height="\d+"', tag), tag
        assert re.search(r'srcset="[^"]+ \d+w, [^"]+ \d+w', tag), tag
        assert 'sizes="' in tag, tag


@pytest.mark.django_db
def test_picture_files_exist(client, settings):
    """Every srcset entry is a real file in static/images/sample/ with the stated width."""
    from PIL import Image

    settings.PLANNER_ENABLED = True
    html = get_home(client)
    static_root = Path(django_settings.BASE_DIR) / "static"
    entries = set(re.findall(r"/static/(images/sample/[^ \"]+) (\d+)w", html))
    assert len(entries) > 40
    for path, width in entries:
        with Image.open(static_root / path) as image:
            assert image.width == int(width), path


def test_sample_pictures_have_credits():
    folder = Path(django_settings.BASE_DIR) / "static" / "images" / "sample"
    credits = (folder / "CREDITS.txt").read_text()
    assert "Replace with the client's own photos before launch." in credits
    assert "CC BY 4.0" in credits


@pytest.mark.django_db
def test_no_line_drawings_or_room_plan(client, settings):
    settings.PLANNER_ENABLED = True
    html = get_home(client)
    for old in ['class="drawing"', "room-plan", "Product photo", 'class="frame"', "ph--"]:
        assert old not in html, old


@pytest.mark.django_db
def test_alt_text(client, settings):
    settings.PLANNER_ENABLED = True
    html = get_home(client)
    # Pictures that carry meaning have alt text.
    assert 'alt="Living room with a cream sofa, an amber armchair' in html
    assert 'alt="Navy steel almirah against an amber wall"' in html
    assert 'alt="3D view of a living room planned' in html
    # Pictures inside a link or card that names them are decorative.
    for tile in re.findall(r'<a class="tile".*?</a>', html, flags=re.S):
        assert 'alt=""' in tile
    for card in re.findall(r'<article class="product-card">.*?</article>', html, flags=re.S):
        assert 'alt=""' in card


# ---------- Products ----------


@pytest.mark.django_db
def test_product_cards_match_the_design(client):
    html = get_home(client)
    cards = re.findall(r'<article class="product-card">.*?</article>', html, flags=re.S)
    text = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", card)).strip() for card in cards]
    assert text == [
        # The cards are the sample products (catalog.sample), as on their product pages. A
        # discount: the struck MRP and "N% off" after the price (no badge, no Save line).
        # Sample MRPs show only while SHOW_SAMPLE_CONTENT is True (dev settings).
        "Three seater fabric sofa, grey Price ₹33,999 MRP ₹35,800 5% off",
        "Two door steel almirah with locker Price ₹15,299 MRP ₹21,900 30% off",
        "Wide lounge chair, mustard velvet Price ₹11,250 MRP ₹13,800 18% off",
        # Made to order with no day count: lead_time_days is empty until the client gives it.
        "Four seater wooden dining set Price ₹1,24,999 Made to order",
        "Kids single cot with two drawers Price ₹18,750 MRP ₹22,100 15% off",
        "Five tier open bookshelf Price ₹8,999 MRP ₹11,000 18% off",
        "Carved wooden sofa with cushions Price ₹86,500 Made to order",
        "Brass floor lamp with fabric shade Price ₹4,250 MRP ₹6,100 30% off Out of stock",
    ]
    assert 'href="/product/three-seater-fabric-sofa-grey/"' in html
    for slug in home_sample.FEATURED:
        assert client.get(f"/product/{slug}/").status_code == 200


@pytest.mark.django_db
def test_a_discounted_product_still_shows_when_it_is_out_of_stock(client, use_content):
    content = home_sample.get_home_content()
    content["products"][0]["status"] = "out_of_stock"
    use_content(content)
    html = get_home(client)
    first = re.search(r'<article class="product-card">.*?</article>', html, flags=re.S).group()
    assert '<span class="price__off">5% off</span>' in first and "Out of stock" in first


# ---------- Offer ----------


@pytest.mark.django_db
def test_offer_block(client):
    html = get_home(client)
    offer = section(html, 'id="home-offer"')
    assert '<h2 id="home-offer">15% off steel almirahs</h2>' in offer
    assert "until 31 January 2027. The discount is already in the price." in offer
    assert '<a class="btn btn--dark" href="/offers/steel-almirahs/">See the offer</a>' in offer
    assert 'class="offer surface-amber"' in offer


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/offers/x/"])
def test_offer_placeholder_page(client, path):
    response = client.get(path)
    assert response.status_code == 200
    assert "This page is being prepared." in response.content.decode()


# ---------- Plan your space in 3D ----------

STEPS = [
    "Enter your room size",
    "Place furniture and choose finishes",
    "Get a quotation with GST and book online",
]
NOTE = "Until the planner opens, send us your room size and we will plan it with you."


def check_section_design(plan):
    """The parts that are the same with the planner on and off."""
    assert '<h2 id="design-3d-title">Plan your space in 3D</h2>' in plan
    assert (
        "Plan a kitchen, living room or bedroom at home and know the cost before you order." in plan
    )
    assert re.findall(r"<li>([^<]+)</li>", plan) == STEPS
    assert "room-4-1000.webp 1000w" in plan
    box = plan.split('class="estimate">')[1].split("</dl>")[0]
    estimate = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", box))
    assert (
        estimate.split()
        == (
            "Sample estimate Curved sofa ₹42,000 Lounge chair ₹9,500 Coffee table ₹6,500 "
            "Shelf, sideboard, lamp ₹21,500 GST 18% ₹14,310 Total ₹93,810"
        ).split()
    )
    # Right after the offer, the navy block meets the amber one.
    assert "plan--after-offer" in plan


@pytest.mark.django_db
def test_3d_section_with_the_planner_off(client, settings):
    settings.PLANNER_ENABLED = False
    html = get_home(client)
    plan = section(html, 'id="design-3d"')
    assert '<section class="plan surface-navy plan--after-offer" id="design-3d"' in plan
    check_section_design(plan)
    assert '<span class="badge badge--amber">Opening soon</span>' in plan
    assert plan.index("Opening soon") < plan.index("<h2")
    assert '<a class="btn btn--primary" href="/contact/">Plan your room with us</a>' in plan
    assert f'<p class="plan__note">{NOTE}</p>' in plan
    assert "Start designing" not in plan
    assert "/planner/" not in html


@pytest.mark.django_db
def test_3d_section_with_the_planner_on(client, settings):
    settings.PLANNER_ENABLED = True
    html = get_home(client)
    plan = section(html, 'id="design-3d"')
    check_section_design(plan)
    assert '<a class="btn btn--primary" href="/planner/">Start designing</a>' in plan
    assert "Opening soon" not in plan
    assert NOTE not in plan
    assert "Plan your room with us" not in plan


@pytest.mark.django_db
def test_3d_section_after_products_keeps_its_gap(client, use_content):
    use_content(content_without("offer"))
    html = get_home(client)
    assert 'id="design-3d"' in html
    assert "plan--after-offer" not in html


def test_preview_3d_is_gone():
    root = Path(django_settings.BASE_DIR)
    for folder in ("core", "templates", "static", "catalog", "content", "config"):
        for path in (root / folder).rglob("*.*"):
            if path.suffix in {".py", ".html", ".css", ".js"} and path.name != "test_home.py":
                assert "preview_3d" not in path.read_text(encoding="utf-8"), path


# ---------- Help ----------


@pytest.mark.django_db
def test_help_without_whatsapp_shows_contact_only(client):
    help_html = section(get_home(client), 'id="home-help"')
    assert '<h2 id="home-help">Not sure what fits?</h2>' in help_html
    assert "WhatsApp" not in help_html
    assert '<a class="btn btn--secondary" href="/contact/">Contact us</a>' in help_html


@pytest.mark.django_db
def test_help_with_whatsapp_shows_both_buttons(client, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        fill_settings(whatsapp_number="+91 94000 00000")
    help_html = section(get_home(client), 'id="home-help"')
    assert "Send your room size and a photo on WhatsApp." in help_html
    assert (
        '<a class="btn btn--dark" href="https://wa.me/919400000000" rel="noopener">'
        "Chat on WhatsApp</a>"
    ) in help_html
    assert "Contact us" in help_html


# ---------- Links and content rules ----------


@pytest.mark.django_db
@pytest.mark.parametrize("enabled", [False, True])
def test_every_link_on_the_home_page_works(client, settings, enabled):
    settings.PLANNER_ENABLED = enabled
    page = parse(get_home(client))
    links = {h.split("#")[0] for h in page.hrefs if h.startswith("/")}
    assert len(links) > 25
    for link in sorted(links):
        if link.startswith("/static/"):
            continue
        if link.startswith("/planner/"):
            # Only with the planner on. The planner app is not installed in tests; its links
            # follow PRD "Planner links".
            assert enabled and link == "/planner/"
            continue
        assert client.get(link).status_code == 200, link


@pytest.mark.django_db
def test_every_room_tile_opens_its_room_page(client):
    html = get_home(client)
    rooms = section(html, 'id="home-interior"')
    assert re.findall(r'<a class="tile" href="([^"]+)">', rooms) == [
        "/home-interior/kitchen/",
        "/home-interior/bedroom/",
        "/home-interior/dining/",
        "/home-interior/living-room/",
    ]


@pytest.mark.django_db
@pytest.mark.parametrize("show_samples", [True, False])
def test_no_invented_claims(client, settings, django_capture_on_commit_callbacks, show_samples):
    """Reviews, ratings and stars only inside "What our customers say", and there only as
    real reviews or with the Sample tag. With SHOW_SAMPLE_CONTENT False (production) and no
    real reviews, none at all."""
    settings.PLANNER_ENABLED = True
    settings.SHOW_SAMPLE_CONTENT = show_samples
    with django_capture_on_commit_callbacks(execute=True):
        fill_settings(whatsapp_number="+91 94000 00000")
    html = get_home(client)
    marker = 'id="home-reviews"'
    if show_samples:
        reviews = section(html, marker)
        cards = reviews.split('<div class="reviews__card"')[1:]
        assert len(cards) == 6
        for card in cards:  # Every card is a marked sample (no real reviews until S2).
            assert '<span class="reviews__tag">Sample</span>' in card
        html = html.replace(reviews, "")
    else:
        assert marker not in html
    assert "reviews__star" not in html
    # The footer's link to the warranty page is not a claim.
    text = re.sub(r"<[^>]+>", " ", html.replace(">Warranty</a>", "></a>")).lower()
    for word in [
        "review",
        "rating",
        "warranty",
        "guarantee",
        "award",
        "customers",
        "free delivery",
        "delivered in",
        "best seller",
        "★",
    ]:
        assert word not in text, word
