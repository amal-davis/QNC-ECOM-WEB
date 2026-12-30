"""The home page (S1, premium redesign): the two paths, the sections with and without data, the
pictures and what loads first, the 3D band, the help line, links and content rules. The look
(shades, contrast, motion) is in test_home_night.py, the picture slots in
test_home_pictures.py."""

import re
from collections import Counter
from pathlib import Path

import pytest
from django.conf import settings as django_settings

from core import home_pictures, home_sample
from core.tests.test_ui import fill_settings, parse

SECTIONS = {
    # Content key: text that only that section renders.
    "rooms": 'id="home-interior"',
    "ranges": 'id="home-ranges"',
    "offer": 'class="night-offer"',
    "products": 'id="home-products"',
    "testimonials": 'id="home-reviews"',
}
ALWAYS = ['id="home-title"', 'id="design-3d"', 'id="home-help"']
SHOWROOM = {"address_line1": "1 Main Road", "city": "Kochi", "pincode": "682001"}


@pytest.fixture
def use_content(monkeypatch):
    def apply(**changes):
        content = {**home_sample.get_home_content(), **changes}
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
    assert '<h1 id="home-title">Furniture and home interiors</h1>' in html
    assert '<p class="opening__tagline">Quality Never Compromise</p>' in html
    assert "<title>QNC Interior | Furniture and home interiors</title>" in html
    assert re.search(r'<meta name="description" content="[^"]{40,160}">', html)


@pytest.mark.django_db
def test_sections_in_order(client, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        fill_settings(**SHOWROOM)
    html = main_of(get_home(client))
    markers = [
        'id="home-title"',
        'class="paths"',
        'id="home-interior"',
        'id="design-3d"',
        'id="home-ranges"',
        'class="night-offer"',
        'id="home-products"',
        'id="home-reviews"',
        'id="visit"',
        'id="home-help"',
    ]
    positions = [html.index(marker) for marker in markers]
    assert positions == sorted(positions)
    levels = [int(n) for n in re.findall(r"<h([1-6])", html)]
    assert levels[0] == 1
    assert all(after - before <= 1 for before, after in zip(levels, levels[1:], strict=False))


@pytest.mark.django_db
def test_ids_are_unique(client, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        fill_settings(**SHOWROOM)
    page = parse(get_home(client))
    assert [name for name, count in Counter(page.ids).items() if count > 1] == []
    assert set(page.labelled_by) <= set(page.ids)


@pytest.mark.django_db
def test_the_old_banner_and_its_files_are_gone(client):
    html = get_home(client)
    for old in ("hero__", "slider.js", "data-slider", "plan__", "/images/sample/slide-"):
        assert old not in html, old
    root = Path(django_settings.BASE_DIR)
    for name in (
        "static/js/slider.js",
        "templates/home/banner.html",
        "templates/home/design_3d.html",
    ):
        assert not (root / name).exists(), name


# ---------- Choose your path ----------


@pytest.mark.django_db
def test_two_paths_each_with_one_link(client):
    opening = section(get_home(client), 'id="home-title"')
    paths = re.split(r'<div class="path path--\d', opening)[1:]
    assert len(paths) == 2
    for path, title, url, button in zip(
        paths,
        ("Home interiors", "Shop furniture"),
        ("/home-interior/", "/shop/"),
        ("See home interiors", "Shop all furniture"),
        strict=True,
    ):
        assert f"<h2>{title}</h2>" in path
        assert re.findall(r"<a [^>]*>[^<]*</a>", path) == [
            f'<a class="btn btn--night" href="{url}">{button}</a>'
        ]


@pytest.mark.django_db
def test_book_a_consultation_is_the_one_solid_amber_button(client):
    main = main_of(get_home(client))
    assert re.findall(r'<a class="btn btn--primary"[^>]*>[^<]*</a>', main) == [
        '<a class="btn btn--primary" href="/home-interior/#enquiry">Book a consultation</a>'
    ]
    assert 'id="enquiry"' in client.get("/home-interior/").content.decode()
    others = set(re.findall(r'<a class="(btn [^"]*)"', main)) - {"btn btn--primary"}
    assert others == {"btn btn--night"}


# ---------- Sections with and without data ----------


@pytest.mark.django_db
def test_sample_content_fills_every_section(client):
    html = main_of(get_home(client))
    for marker in SECTIONS.values():
        assert marker in html
    names = re.findall(r'<span class="night-tile__name">([^<]+)</span>', html)
    assert names == [
        *("Kitchen", "Bedroom", "Dining", "Living room"),
        *("Steel furniture", "Wooden furniture", "Sofas", "Kids", "Accessories"),
    ]
    assert html.count('<article class="product-card">') == 4
    shop = section(html, 'id="home-ranges"')
    assert re.findall(r'<a class="night-tile" href="([^"]+)">', shop) == [
        f"/shop/{slug}/" for slug in ("steel", "wooden", "sofas", "kids", "accessories")
    ]
    # Every sample picture is marked, in its own box: 2 paths, 9 tiles, the 3D band.
    assert html.count("night-sample") == 2 + 9 + 1


@pytest.mark.django_db
@pytest.mark.parametrize("key", SECTIONS)
def test_a_section_with_no_data_disappears(client, use_content, key):
    use_content(**{key: None if key == "offer" else []})
    html = get_home(client)
    gone = {SECTIONS[key]} | ({SECTIONS["offer"]} if key == "ranges" else set())
    for marker in SECTIONS.values():
        assert (marker in html) is (marker not in gone), marker
    for marker in ALWAYS:
        assert marker in html


@pytest.mark.django_db
def test_without_samples_plain_blocks_and_no_address(client, settings):
    """Production before any content: every way in still works, with no pictures at all."""
    settings.SHOW_SAMPLE_CONTENT = False
    html = main_of(get_home(client))
    assert "<img" not in html and "<picture" not in html and "Sample" not in html
    assert html.count("path--plain") == 2
    assert html.count("night-tiles--plain") == 2 and html.count('class="night-tile"') == 9
    assert "band--plain" in section(html, 'id="design-3d"')
    for marker in ALWAYS:
        assert marker in html
    for gone in ("offer", "products", "testimonials"):
        assert SECTIONS[gone] not in html
    assert 'id="visit"' not in html
    assert "preload" not in get_home(client).split("</head>")[0].replace(
        'rel="preload" href="/static/fonts', ""
    )


# ---------- Pictures ----------


def img_tags(html):
    return re.findall(r"<img [^>]*>", html)


@pytest.mark.django_db
def test_first_picture_loads_first_and_the_rest_lazily(client, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        fill_settings(**SHOWROOM)
    html = get_home(client)
    images = [tag for tag in img_tags(main_of(html)) if "/static/images/" in tag]
    assert 'fetchpriority="high"' in images[0] and "hero-interiors-desktop" in images[0]
    assert "loading=" not in images[0]
    for tag in images[1:]:
        assert 'loading="lazy"' in tag and "fetchpriority" not in tag, tag
    # Preloaded: the same AVIF files, one line for phones and one for wider screens.
    first = home_pictures.picture("hero-interiors")
    preloads = re.findall(r'<link rel="preload" as="image"[^>]*>', html.split("</head>")[0])
    assert len(preloads) == 2
    for tag, crop in zip(preloads, (first["phone"], first["desktop"]), strict=True):
        assert 'type="image/avif"' in tag
        assert f'media="{crop["media"]}"' in tag
        assert f'imagesrcset="{crop["avif"]}" imagesizes="{crop["sizes"]}"' in tag


@pytest.mark.django_db
def test_every_picture_has_a_size_a_srcset_and_an_empty_alt(
    client, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        fill_settings(**SHOWROOM)
    html = main_of(get_home(client))
    tags = [t for t in re.findall(r"<(?:img|source) [^>]*>", html) if "/static/images/" in t]
    # 13 slots and 4 products.
    assert sum(tag.startswith("<img") for tag in tags) == 13 + 4
    for tag in tags:
        assert re.search(r' width="\d+" height="\d+"', tag), tag
        assert re.search(r'srcset="[^"]+ \d+w', tag) and 'sizes="' in tag, tag
        if tag.startswith("<img"):
            # Decorative: the words on or beside the picture name it.
            assert 'alt=""' in tag, tag


@pytest.mark.django_db
def test_picture_files_exist(client, django_capture_on_commit_callbacks):
    """Every srcset entry is a real file with the stated width."""
    from PIL import Image

    with django_capture_on_commit_callbacks(execute=True):
        fill_settings(**SHOWROOM)
    static_root = Path(django_settings.BASE_DIR) / "static"
    entries = set(re.findall(r"/static/(images/[^ \"]+) (\d+)w", main_of(get_home(client))))
    assert len(entries) > 100
    for path, width in entries:
        with Image.open(static_root / path) as image:
            assert image.width == int(width), path


def test_sample_pictures_have_credits():
    folder = Path(django_settings.BASE_DIR) / "static" / "images" / "sample"
    credits = (folder / "CREDITS.txt").read_text()
    assert "Replace with the client's own photos before launch." in credits
    assert "CC BY 4.0" in credits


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
    ]
    assert 'href="/product/three-seater-fabric-sofa-grey/"' in html
    assert len(home_sample.FEATURED) == 8  # the empty cart offers them all
    for slug in home_sample.FEATURED:
        assert client.get(f"/product/{slug}/").status_code == 200


@pytest.mark.django_db
def test_a_discounted_product_still_shows_when_it_is_out_of_stock(client, use_content):
    products = home_sample.get_home_content()["products"]
    products[0]["status"] = "out_of_stock"
    use_content(products=products)
    html = get_home(client)
    first = re.search(r'<article class="product-card">.*?</article>', html, flags=re.S).group()
    assert '<span class="price__off">5% off</span>' in first and "Out of stock" in first


# ---------- Offer ----------


@pytest.mark.django_db
def test_offer_is_one_thin_line(client):
    shop = section(get_home(client), 'id="home-ranges"')
    offer = shop[shop.index('<p class="night-offer">') :].split("</p>")[0]
    assert "15% off steel almirahs, until 31 January 2027." in offer
    assert '<a class="night-link" href="/offers/steel-almirahs/">See the offer</a>' in offer


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/offers/x/"])
def test_offer_placeholder_page(client, path):
    response = client.get(path)
    assert response.status_code == 200
    assert "This page is being prepared." in response.content.decode()


# ---------- Plan your space in 3D ----------

NOTE = "Until the planner opens, send us your room size and we will plan it with you."


@pytest.mark.django_db
@pytest.mark.parametrize("enabled", [False, True])
def test_3d_band_with_the_planner_on_and_off(client, settings, enabled):
    settings.PLANNER_ENABLED = enabled
    html = get_home(client)
    band = section(html, 'id="design-3d"')
    assert '<h2 id="design-3d-title">Plan your space in 3D</h2>' in band
    assert "know the cost before you order." in band
    assert "band-3d-desktop-" in band and "band-3d-phone-" in band
    if enabled:
        assert '<a class="btn btn--night" href="/planner/">Start designing</a>' in band
        assert "Opening soon" not in band and NOTE not in band
        assert "Plan your room with us" not in band
    else:
        assert band.index('<p class="band__label">Opening soon</p>') < band.index("<h2")
        assert '<a class="btn btn--night" href="/contact/">Plan your room with us</a>' in band
        assert f'<p class="band__note">{NOTE}</p>' in band
        assert "Start designing" not in band
        assert "/planner/" not in html


def test_interiors_estimate_still_comes_from_calculate_gst(monkeypatch):
    """The Home interior pages' 3D band: its sample estimate, stage by stage."""
    calls = []
    real = home_sample.calculate_gst

    def spy(lines, state):
        calls.append(len(lines))
        return real(lines, state)

    monkeypatch.setattr(home_sample, "calculate_gst", spy)
    estimate = home_sample.planner_sample()["estimate"]
    assert sorted(calls) == [1, 3, 4, 4]
    assert [stage["total_value"] for stage in estimate["stages"]] == [0, 49560, 68440, 93810]
    assert str(estimate["total"]) == "93810.00"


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
    assert '<a class="btn btn--night" href="/contact/">Contact us</a>' in help_html


@pytest.mark.django_db
def test_help_with_whatsapp_shows_both_buttons(client, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        fill_settings(whatsapp_number="+91 94000 00000")
    help_html = section(get_home(client), 'id="home-help"')
    assert "Send your room size and a photo on WhatsApp." in help_html
    assert (
        '<a class="btn btn--night" href="https://wa.me/919400000000" rel="noopener">'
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
    assert re.findall(r'<a class="night-tile" href="([^"]+)">', rooms) == [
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
