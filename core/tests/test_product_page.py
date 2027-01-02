"""The product page (S1, PRD page 7, docs/DESIGN.md "Product page"): /product/<slug>/.
Its own page tests run on both sources of products."""

import json
import re
from pathlib import Path
from urllib.parse import quote

import pytest
from django.conf import settings as django_settings
from django.urls import reverse

from catalog import database, sample
from catalog.models import ProductImage, ProductVariant
from catalog.tests.factory import copy_samples
from core import home_sample
from core.tests.test_ui import fill_settings, parse

STATIC = Path(django_settings.BASE_DIR) / "static"
ALMIRAH = "two-door-steel-almirah-with-locker"
BED = "sheesham-wood-bed-with-headboard"
SOFA_CREAM = "three-seater-fabric-sofa-cream"
LAMP = "brass-floor-lamp-with-fabric-shade"  # Out of stock.
DINING = "four-seater-wooden-dining-set"  # Made to order.
WHATSAPP = "+91 94000 00000"


@pytest.fixture(params=["sample", "database"])
def client(request, client):
    """Every page test here runs twice: on the samples, and on the same products as rows in the
    database, with the sample discounts as their prior prices."""
    if request.param == "database":
        request.getfixturevalue("db")
        request.getfixturevalue("settings").CATALOGUE_SOURCE = "database"
        prior = copy_samples()
        request.getfixturevalue("monkeypatch").setattr(database, "prior_prices", lambda: prior)
    return client


# For what only the samples have: their own picture files, MRPs and boxes for the client.
samples_only = pytest.mark.parametrize("client", ["sample"], indirect=True)


@pytest.fixture
def whatsapp(django_capture_on_commit_callbacks):
    """SiteSettings with a WhatsApp number. Saving clears the cache after commit, so the
    commit callbacks run here, as in test_home."""
    with django_capture_on_commit_callbacks(execute=True):
        fill_settings(whatsapp_number=WHATSAPP)


def get(client, path, status=200):
    response = client.get(path)
    assert response.status_code == status, path
    return response.content.decode()


def main(html):
    return html[html.index("<main") : html.index("</main>")]


def text_of(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def json_ld(html):
    blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, flags=re.S)
    return {data["@type"]: data for data in map(json.loads, blocks)}


def variant_data(html):
    found = re.search(r'<script id="product-variants" type="application/json">(.*?)</script>', html)
    return json.loads(found.group(1))


def skus(slug):
    return [v.sku for v in sample.product_page(slug).variants]


def css():
    """product.css, then rail.css (the related slider, shared with the cart page)."""
    return "\n".join(
        (STATIC / "css" / name).read_text(encoding="utf-8") for name in ("product.css", "rail.css")
    )


def js():
    """product.js, then rail.js (the row helpers and the related slider)."""
    return "\n".join(
        (STATIC / "js" / name).read_text(encoding="utf-8") for name in ("product.js", "rail.js")
    )


# ---------- URL ----------


def test_url_is_outside_the_category_path():
    assert reverse("catalog:product", args=[ALMIRAH]) == f"/product/{ALMIRAH}/"


@pytest.mark.django_db
def test_every_sample_product_has_a_page(client):
    for product in sample.sample_products():
        html = get(client, f"/product/{product.slug}/")
        assert f'<h1 class="product__name">{product.name}</h1>' in html


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/product/no-such-thing/", f"/shop/p/{ALMIRAH}/"])
def test_unknown_product_and_the_old_url_are_404(client, path):
    get(client, path, status=404)


# ---------- Links from the cards ----------


@pytest.mark.django_db
def test_home_cards_link_to_product_pages(client, settings):
    html = get(client, "/")
    links = re.findall(r'<a class="product-card__link" href="([^"]+)">', html)
    on_home = home_sample.FEATURED[: home_sample.FEATURED_ON_HOME]
    if settings.CATALOGUE_SOURCE == "database":
        # Not the samples' own list: the first products that can be bought. None of the copies is
        # ticked as featured; catalog/tests/test_database_cart.py has those that are.
        on_home = [
            p.slug
            for p in sample.sample_products()
            if sample.product_page(p.slug).default.available
        ][: home_sample.FEATURED_ON_HOME]
    assert links == [f"/product/{slug}/" for slug in on_home]
    for link in links:
        get(client, link)


@pytest.mark.django_db
def test_home_cards_match_their_product_pages(client):
    for card in home_sample.get_home_content()["products"]:
        page = sample.product_page(card["url"].split("/")[2])
        assert card["name"] == page.product.name
        assert card["price"] == page.default.price and card["mrp"] == page.default.mrp


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/shop/", "/shop/steel/two-door-almirahs/"])
def test_shop_cards_link_to_product_pages(client, path):
    html = get(client, path)
    links = re.findall(r'<a class="product-card__link" href="([^"]+)">', html)
    assert links and all(re.fullmatch(r"/product/[a-z0-9-]+/", link) for link in links)
    get(client, links[0])


# ---------- Top of the page ----------


@pytest.mark.django_db
def test_breadcrumb(client):
    html = get(client, f"/product/{ALMIRAH}/")
    crumb = html[
        html.index('<nav class="breadcrumb"') : html.index(
            "</nav>", html.index('<nav class="breadcrumb"')
        )
    ]
    assert (
        text_of(crumb)
        == "Home Steel furniture Two door almirahs Two door steel almirah with locker"
    )
    assert 'href="/shop/steel/two-door-almirahs/"' in crumb
    assert '<span aria-current="page">Two door steel almirah with locker</span>' in crumb


@pytest.mark.django_db
def test_details_column(client, settings):
    settings.SHOW_SAMPLE_CONTENT = True
    html = main(get(client, f"/product/{ALMIRAH}/"))
    assert '<p class="product__size" data-size-line>Steel · 91 × 48 × 168 cm</p>' in html
    page = sample.product_page(ALMIRAH)
    assert f'<p class="product__summary">{page.short_description}</p>' in html
    assert '<p class="price price--large">' in html
    assert '<span class="price__off">30% off</span>' in html
    assert '<p class="product__tax">Inclusive of all taxes</p>' in html
    assert '<p class="product__in">In stock</p>' in html
    assert 'aria-live="polite" data-announce' in html
    assert (
        '<button class="btn btn--dark buy__add" type="submit" data-add>Add to cart</button>' in html
    )
    # No Buy Now until the cart and checkout exist (S3).
    assert "Buy now" not in html and "Buy Now" not in html


# ---------- Variants ----------


@pytest.mark.django_db
@samples_only
def test_variants_change_the_price_and_the_url(client, settings):
    settings.SHOW_SAMPLE_CONTENT = True
    short, tall, tallest = skus(ALMIRAH)
    html = get(client, f"/product/{ALMIRAH}/?variant={tall}")
    top = main(html)
    assert "₹16,999" in top and "₹19,499" in top and "12% off" in top
    assert '<p class="product__size" data-size-line>Steel · 91 × 48 × 183 cm</p>' in top
    assert f'<input type="radio" name="variant" value="{tall}" checked>' in top
    assert "Height: <span data-option-chosen>183 cm</span>" in top
    assert f'<input type="hidden" name="variant" value="{tall}" data-buy-sku>' in top
    # The chosen variant's Dimensions panel shows; the others are hidden.
    assert f'<div class="dims" data-dims="{tall}">' in top
    assert f'<div class="dims" data-dims="{short}" hidden>' in top
    # product.js gets every variant from the server, with a URL relative to the page.
    data = variant_data(html)
    assert [v["sku"] for v in data] == [short, tall, tallest]
    assert data[1] | {"whatsapp": ""} == {
        "sku": tall,
        "label": "183 cm",
        "price": "₹16,999",
        "mrp": "₹19,499",
        "off": "12% off",
        "status": "in_stock",
        "leadDays": None,
        "sizeLine": "Steel · 91 × 48 × 183 cm",
        "url": f"?variant={tall}",
        "picture": None,
        "whatsapp": "",
    }
    assert 'history.replaceState(null, "", data.url)' in js()


@pytest.mark.django_db
def test_unavailable_option_is_crossed_out_and_disabled(client):
    tallest = skus(ALMIRAH)[2]
    html = main(get(client, f"/product/{ALMIRAH}/"))
    option = html[html.index(f'value="{tallest}"') - 120 : html.index(f'value="{tallest}"') + 200]
    assert 'class="option option--off"' in option
    assert f'<input type="radio" name="variant" value="{tallest}" disabled>' in option
    assert '<span class="visually-hidden">, unavailable</span>' in option
    assert "text-decoration: line-through;" in css()


@pytest.mark.django_db
@pytest.mark.parametrize("query", ["?variant=nope", "?variant=", "?variant=STL-0017-198"])
def test_unknown_or_unavailable_variant_shows_the_default(client, query):
    html = get(client, f"/product/{ALMIRAH}/{query}")
    default = skus(ALMIRAH)[0]
    assert f'<input type="radio" name="variant" value="{default}" checked>' in html
    assert f'<link rel="canonical" href="http://testserver/product/{ALMIRAH}/">' in html


@pytest.mark.django_db
def test_variant_sizes_and_bed_sizes(client):
    queen, king = skus(BED)
    html = main(get(client, f"/product/{BED}/?variant={king}"))
    assert "Sheesham wood · 188 × 208 × 100 cm" in html
    king_panel = html[html.index(f'data-dims="{king}"') :]
    king_panel = king_panel[: king_panel.index("</table>")]
    assert '<th scope="row">Mattress width</th><td>182.9 cm</td>' in king_panel
    assert "Bed size: <span data-option-chosen>King</span>" in html


@pytest.mark.django_db
def test_product_without_variants_has_no_selector(client):
    html = main(get(client, f"/product/{SOFA_CREAM}/"))
    assert "data-options" not in html and "<fieldset" not in html
    assert len(variant_data(get(client, f"/product/{SOFA_CREAM}/"))) == 1


@pytest.mark.django_db
def test_variant_form_works_without_javascript(client):
    html = main(get(client, f"/product/{ALMIRAH}/"))
    form = html[
        html.index('<form class="options"') : html.index(
            "</form>", html.index('<form class="options"')
        )
    ]
    assert f'method="get" action="/product/{ALMIRAH}/"' in form
    assert (
        '<noscript><button class="btn btn--secondary options__submit" type="submit">'
        "Show this height</button></noscript>" in form
    )


# ---------- Also available in ----------


@pytest.mark.django_db
def test_also_available_in_links_the_other_colours(client):
    html = main(get(client, f"/product/{SOFA_CREAM}/"))
    block = html[
        html.index('<div class="colours">') : html.index(
            "</ul>", html.index('<div class="colours">')
        )
    ]
    assert '<p class="colours__label" id="colours-label">Also available in</p>' in block
    links = re.findall(r'<a class="colour( is-current)?" href="([^"]+)"', block)
    assert [href for _current, href in links] == [
        f"/product/{slug}/" for slug in sample.FAMILIES["three-seater-fabric-sofa"]
    ]
    assert [bool(current) for current, _href in links] == [False, True, False, False]
    assert 'aria-current="page" title="Cream"' in block
    assert '<span class="visually-hidden">Three seater fabric sofa, rust</span>' in block
    for _current, href in links:
        get(client, href)


@pytest.mark.django_db
def test_no_colour_squares_without_a_family(client):
    assert "Also available in" not in get(client, f"/product/{ALMIRAH}/")


# ---------- SEO ----------


@pytest.mark.django_db
@samples_only
def test_title_description_canonical_and_og_image(client):
    tall = skus(ALMIRAH)[1]
    html = get(client, f"/product/{ALMIRAH}/?variant={tall}")
    page = sample.product_page(ALMIRAH)
    assert "<title>Two door steel almirah with locker | " in html
    assert f'<meta name="description" content="{page.short_description}">' in html
    assert f'<link rel="canonical" href="http://testserver/product/{ALMIRAH}/">' in html
    assert (
        '<meta property="og:image" content="http://testserver/static/images/sample/p_almirah.jpg">'
        in html
    )
    other = get(client, f"/product/{SOFA_CREAM}/")
    assert other.count("<title>") == 1 and "<title>Three seater fabric sofa, cream | " in other


@pytest.mark.django_db
@samples_only
def test_product_json_ld(client, settings):
    settings.SHOW_SAMPLE_CONTENT = True
    html = get(client, f"/product/{ALMIRAH}/")
    data = json_ld(html)
    product = data["Product"]
    page = sample.product_page(ALMIRAH)
    assert product["name"] == page.product.name
    assert product["sku"] == page.sku
    assert product["description"] == page.short_description
    assert product["brand"] == {"@type": "Brand", "name": "QNC Interior"}
    assert len(product["image"]) == 4 and all(
        i.startswith("http://testserver/static/") for i in product["image"]
    )
    assert [o["sku"] for o in product["offers"]] == skus(ALMIRAH)
    assert [o["price"] for o in product["offers"]] == ["15299.00", "16999.00", "18499.00"]
    assert {o["priceCurrency"] for o in product["offers"]} == {"INR"}
    assert [o["availability"] for o in product["offers"]] == [
        "https://schema.org/InStock",
        "https://schema.org/InStock",
        "https://schema.org/OutOfStock",
    ]
    assert (
        product["offers"][1]["url"]
        == f"http://testserver/product/{ALMIRAH}/?variant={skus(ALMIRAH)[1]}"
    )


@pytest.mark.django_db
@pytest.mark.parametrize("slug", [ALMIRAH, SOFA_CREAM, LAMP, DINING])
def test_no_rating_or_review_in_json_ld(client, slug):
    html = get(client, f"/product/{slug}/")
    blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, flags=re.S)
    for block in blocks:
        assert "aggregateRating" not in block and "review" not in block.lower()


@pytest.mark.django_db
def test_availability_for_made_to_order_and_out_of_stock(client):
    assert json_ld(get(client, f"/product/{DINING}/"))["Product"]["offers"][0]["availability"] == (
        "https://schema.org/MadeToOrder"
    )
    assert json_ld(get(client, f"/product/{LAMP}/"))["Product"]["offers"][0]["availability"] == (
        "https://schema.org/OutOfStock"
    )


@pytest.mark.django_db
def test_breadcrumb_json_ld(client):
    data = json_ld(get(client, f"/product/{ALMIRAH}/"))["BreadcrumbList"]
    assert [item["name"] for item in data["itemListElement"]] == [
        "Home",
        "Steel furniture",
        "Two door almirahs",
        "Two door steel almirah with locker",
    ]
    assert data["itemListElement"][-1]["item"] == f"http://testserver/product/{ALMIRAH}/"


# ---------- WhatsApp and the planner ----------


@pytest.mark.django_db
def test_no_whatsapp_button_without_a_number(client):
    html = main(get(client, f"/product/{ALMIRAH}/"))
    assert "Enquire on WhatsApp" not in html and "wa.me" not in html


@pytest.mark.django_db
def test_whatsapp_button_with_a_number(client, whatsapp):
    html = main(get(client, f"/product/{ALMIRAH}/"))
    message = quote(
        f"Hi, I am interested in Two door steel almirah with locker, 168 cm: "
        f"http://testserver/product/{ALMIRAH}/?variant={skus(ALMIRAH)[0]}"
    )
    assert f'href="https://wa.me/919400000000?text={message}" rel="noopener" data-whatsapp>' in html
    assert "Enquire on WhatsApp</a>" in html
    # The other variants carry their own message for product.js.
    data = variant_data(get(client, f"/product/{ALMIRAH}/"))
    assert all(v["whatsapp"].startswith("https://wa.me/919400000000?text=") for v in data)


@pytest.mark.django_db
def test_planner_link_on_and_off(client, settings):
    settings.PLANNER_ENABLED = False
    html = main(get(client, f"/product/{ALMIRAH}/"))
    assert "Plan this in your room" not in html and "/planner/" not in html
    settings.PLANNER_ENABLED = True
    html = main(get(client, f"/product/{ALMIRAH}/"))
    assert '<a class="product__planner" href="/planner/">' in html
    assert "Plan this in your room</a>" in html


# ---------- Status: made to order and out of stock ----------


@pytest.mark.django_db
def test_made_to_order_promises_no_days(client):
    html = main(get(client, f"/product/{DINING}/"))
    assert '<p class="product__tag">Made to order</p>' in html
    assert "We'll confirm the delivery date after your order." in html
    assert not re.search(r"\d+\s*days?\b", text_of(html))


@pytest.mark.django_db
@samples_only
def test_lead_time_days_show_only_from_product_data(client, monkeypatch):
    real = sample.product_page

    def with_lead_time(slug):
        page = real(slug)
        for variant in page.variants:
            variant.lead_time_days = 21
        return page

    monkeypatch.setattr(sample, "product_page", with_lead_time)
    html = main(get(client, f"/product/{DINING}/"))
    assert '<p class="product__note">Ready about 21 days after your order.</p>' in html
    assert variant_data(get(client, f"/product/{DINING}/"))[0]["leadDays"] == 21


@pytest.mark.django_db
def test_out_of_stock(client):
    html = main(get(client, f"/product/{LAMP}/"))
    assert '<p class="product__out">Out of stock</p>' in html
    assert "data-add>" not in html and "data-buy-bar" not in get(client, f"/product/{LAMP}/")
    assert 'href="/contact/">Ask us about this product</a>' in html


@pytest.mark.django_db
def test_out_of_stock_enquiry_on_whatsapp(client, whatsapp):
    html = main(get(client, f"/product/{LAMP}/"))
    assert "Enquire on WhatsApp" in html and "Ask us about this product" not in html


# ---------- Sample MRPs ----------


@pytest.mark.django_db
@samples_only
def test_mrp_shows_only_with_the_prior_price_switch(client, settings, monkeypatch):
    settings.SHOW_SAMPLE_CONTENT = True
    for shown in (True, False):
        monkeypatch.setattr("core.templatetags.money.prior_price_shown", lambda value=shown: value)
        html = main(get(client, f"/product/{ALMIRAH}/"))
        assert ("price__mrp" in html) is shown and ("% off" in html) is shown
        data = variant_data(get(client, f"/product/{ALMIRAH}/"))
        assert bool(data[1]["mrp"]) is shown


# ---------- Gallery and viewer ----------


@pytest.mark.django_db
def test_gallery_markup(client):
    html = main(get(client, f"/product/{ALMIRAH}/"))
    gallery = html[
        html.index('<div class="gallery"') : html.index('<div class="product__details">')
    ]
    assert gallery.count('class="gallery__open" type="button"') == 4
    assert 'aria-label="Open picture 1 of 4 full screen"' in gallery
    assert gallery.count('class="gallery__thumb" type="button"') == 4
    assert 'data-gallery-thumb="1" aria-label="Show picture 2 of 4">' in gallery
    assert 'aria-label="Show picture 1 of 4" aria-current="true"' in gallery
    # No "1 / 4" counter on the page picture: the line indicators say which is shown.
    assert "gallery__count" not in gallery and "data-gallery-index" not in gallery
    assert "gallery__count" not in css() and "data-gallery-index" not in js()
    assert "aria-live" not in gallery
    # Every picture keeps its size while loading; only the first loads first.
    images = re.findall(r"<img [^>]+>", gallery)
    assert all('width="' in img and 'height="' in img for img in images)
    assert sum('fetchpriority="high"' in img for img in images) == 1
    assert 'alt="Two door steel almirah with locker"' in images[0]


@pytest.fixture
def own_photo(client, settings, monkeypatch):
    """Gives the almirah's 198 cm variant (in stock here) the third picture, on either source."""
    sku = skus(ALMIRAH)[2]
    if settings.CATALOGUE_SOURCE == "database":
        variant = ProductVariant.objects.get(sku=sku)
        ProductVariant.objects.filter(pk=variant.pk).update(stock_qty=5)
        ProductImage.objects.filter(product=variant.product, sort_order=2).update(variant=variant)
    else:
        details = sample.PRODUCT_DETAILS[ALMIRAH]
        rows = [(*row[:4], True, *row[5:]) for row in details["variants"]]
        changed = {**details, "variants": rows, "own_pictures": {"198": 2}}
        monkeypatch.setitem(sample.PRODUCT_DETAILS, ALMIRAH, changed)
    return sku


def first_shown(html):
    """The place of the picture shown first: the slide, the line, the thumbnail, and the one
    that loads first."""
    gallery = html[
        html.index('<div class="gallery"') : html.index('<div class="product__details">')
    ]
    slides = gallery.split('<li class="gallery__slide')[1:]
    found = [[n for n, slide in enumerate(slides) if slide.startswith(" is-current")]]
    for name in ("line", "thumb"):
        buttons = re.findall(rf"<button [^>]*data-gallery-{name}=[^>]*>", gallery)
        found.append([n for n, button in enumerate(buttons) if 'aria-current="true"' in button])
    found.append([n for n, slide in enumerate(slides) if 'fetchpriority="high"' in slide])
    assert [len(places) for places in found] == [1] * 4 and len({p[0] for p in found}) == 1
    return found[0][0]


@pytest.mark.django_db
def test_a_link_to_a_variant_opens_on_its_own_photo(client, own_photo):
    first, second, third = skus(ALMIRAH)
    path = f"/product/{ALMIRAH}/"
    html = get(client, f"{path}?variant={own_photo}")
    assert first_shown(html) == 2
    assert [v["picture"] for v in variant_data(html)] == [None, None, 2]
    # No choice, an unknown one, or a variant without photos of its own: the first picture.
    for query in ("", "?variant=NOPE", f"?variant={first}", f"?variant={second}"):
        assert first_shown(get(client, path + query)) == 0, query
    # The preview picture for links stays the product's first one.
    previews = re.findall(r'<meta property="og:image" content="([^"]+)"', html)
    assert previews == re.findall(r'<meta property="og:image" content="([^"]+)"', get(client, path))


def test_choosing_a_variant_moves_the_gallery_to_its_own_photo():
    script = js()
    choose = script[script.index("function chooseVariant(") :]
    choose = choose[: choose.index("\n  }\n")]
    assert 'if (typeof data.picture === "number") showPicture(data.picture);' in choose
    gallery = script[script.index("if (gallery) {") : script.index("function chooseVariant(")]
    # One function for a thumbnail, a line, Previous and Next, and a variant.
    assert "var choose = (showPicture = function (index) {" in gallery
    # The page opens on the picture that the server marked, on phones too.
    assert 'if (slide.classList.contains("is-current")) galleryIndex = i;' in gallery
    assert "scrollSlides(galleryIndex, false);\n      if (thumbList) scrollIntoRow(" in gallery


def test_gallery_frame_is_square_and_never_crops():
    rules = re.sub(r"\s+", " ", css())
    assert ".gallery__slide { flex: 0 0 100%; aspect-ratio: 1 / 1;" in rules
    assert ".gallery .pic { object-fit: contain; }" in rules
    assert "4 / 3" not in rules
    # Sideways swipes are left to the browser, so they never block page scrolling: the only
    # touch-action rule is the full-screen viewer's picture area.
    assert rules.count("touch-action") == 1
    assert "touch-action: none;" in blocks(".viewer__stage")
    assert "scroll-snap-type: x mandatory;" in rules


@pytest.mark.django_db
def test_single_picture_has_no_thumbnails_or_count(client):
    html = main(get(client, f"/product/{SOFA_CREAM}/"))
    assert "gallery__thumb" not in html and "gallery__count" not in html
    assert "data-viewer-step" not in html


@pytest.mark.django_db
def test_viewer_is_a_dialog(client):
    html = main(get(client, f"/product/{ALMIRAH}/"))
    viewer = html[html.index("<dialog") : html.index("</dialog>")]
    assert (
        '<dialog class="viewer" id="viewer" aria-label="Pictures of Two door steel almirah '
        'with locker" data-viewer>' in viewer
    )
    assert 'aria-live="polite"' in viewer
    assert '<span class="visually-hidden">Close</span>' in viewer
    assert '<span class="visually-hidden">Previous picture</span>' in viewer
    assert '<span class="visually-hidden">Next picture</span>' in viewer
    assert 'aria-controls="viewer"' in html
    script = js()
    assert "viewer.showModal()" in script and '"ArrowRight"' in script and '"ArrowLeft"' in script
    assert "target.focus({ preventScroll: true });" in script


# ---------- Quantity, Add to cart and the buy bar ----------


@pytest.mark.django_db
def test_quantity_and_add_to_cart_markup(client):
    html = main(get(client, f"/product/{ALMIRAH}/"))
    assert '<form class="buy" action="/cart/add/" method="post" data-buy>' in html
    form = html[
        html.index('<form class="buy"') : html.index("</form>", html.index('<form class="buy"'))
    ]
    assert 'name="csrfmiddlewaretoken"' in form
    # A refused variant's reason shows under the button; the panel can carry a note.
    assert '<p class="buy__error" role="alert" tabindex="-1" hidden data-buy-error></p>' in html
    assert (
        'id="quantity" name="quantity" type="number" inputmode="numeric" min="1" max="10"' in html
    )
    # The stepper and Add to cart share one row; the label is for screen readers.
    assert '<label class="qty__label visually-hidden" for="quantity">Quantity</label>' in html
    added = html[
        html.index('<section class="added"') : html.index(
            "</section>", html.index('<section class="added"')
        )
    ]
    assert 'aria-labelledby="added-title" tabindex="-1" hidden data-added' in added
    assert "Added to cart" in added
    assert '<p class="added__note" hidden data-added-note></p>' in added
    assert '<a class="btn btn--dark" href="/cart/">View cart</a>' in added
    assert "Continue shopping</button>" in added


def test_add_to_cart_is_sent_to_the_session_cart():
    site = (STATIC / "js" / "site.js").read_text(encoding="utf-8")
    # The header count comes from the server; nothing is kept in the browser.
    assert "window.QNCCart = { set: showCartCount };" in site
    assert "qnc-cart-preview" not in site and "localStorage" not in site
    cart_part = site[site.index("Cart count") : site.index("window.QNCCart")]
    assert "sessionStorage" not in cart_part
    add = js()[js().index("function addToCart(") : js().index("if (buy) {")]
    assert ".fetch(form.action, {" in add and 'method: "POST"' in add
    assert "form = form || buy;" in add  # the buy block, or a related card's Add button
    assert "body: new FormData(form)" in add and 'headers: { Accept: "application/json" }' in add
    assert "window.QNCCart.set(result.answer.count)" in add
    # No cart answer (the GitHub Pages preview): the panel only.
    assert "return null; // Not the cart's answer" in add and 'showAdded("")' in add
    assert "showRefused(result.answer.message)" in add


@pytest.mark.django_db
def test_buy_bar_markup(client):
    html = get(client, f"/product/{ALMIRAH}/")
    bar = html[
        html.index('<div class="buy-bar"') : html.index(
            "</div>", html.index('<div class="buy-bar"')
        )
    ]
    assert '<div class="buy-bar" hidden data-buy-bar>' in bar
    assert "<span data-bar-price>₹15,299</span>" in bar
    assert ">Add to cart</button>" in bar and "data-bar-add" in bar


def test_buy_bar_never_covers_the_footer():
    script = js()
    assert 'document.querySelector(".site-footer")' in script
    assert "phone.matches && buttonGone && !footerShown" in script
    assert "entry.boundingClientRect.bottom < 0" in script
    rules = re.sub(r"\s+", " ", css())
    assert "html.has-buy-bar .whatsapp-button { bottom: calc(4.5rem + var(--space-4)); }" in rules
    assert ".buy-bar:not(.buy-bar--static) { display: none !important; }" in rules


def test_buttons_are_at_least_44_px():
    rules = re.sub(r"\s+", " ", css())
    for selector in (".option__label", ".colour", ".qty__step"):
        body = rules[rules.index(selector + " {") :]
        body = body[: body.index("}")]
        assert "var(--tap-size)" in body, selector


# ---------- Information sections ----------


@pytest.mark.django_db
def test_information_sections(client, settings):
    settings.SHOW_SAMPLE_CONTENT = True
    html = main(get(client, f"/product/{ALMIRAH}/"))
    titles = re.findall(
        r'<details class="info__item"( open)?(?: data-dims-section)?>\s*'
        r'<summary class="info__summary">'
        r'<h2 class="info__title">([^<]+)</h2>',
        html,
    )
    assert titles == [
        (" open", "Description"),
        ("", "Key features"),
        ("", "Dimensions"),
        ("", "Material and care"),
        ("", "Delivery"),
        ("", "Returns and warranty"),
        # A real product's blank details are hidden; the samples show a box for the client.
        *([("", "Product details")] if settings.CATALOGUE_SOURCE == "sample" else []),
    ]
    assert '<th scope="row">Width</th><td>91 cm</td>' in html
    assert '<th scope="row">Inside width, each side</th><td>43 cm</td>' in html
    assert (
        'role="img" aria-label="Drawing of the size: width 91 cm, depth 48 cm, height 168 cm"'
        in html
    )
    for label in ("W 91 cm", "D 48 cm", "H 168 cm"):
        assert label in html
    assert (
        "<dt>Material</dt><dd>Steel</dd>" in html
        and "<dt>Finish</dt><dd>Powder-coated, navy</dd>" in html
    )
    assert 'Read our <a href="/refund-policy/">returns, refunds and exchange policy</a>' in html
    assert "<img" not in html[html.index('<div class="product-info">') :].split("</details>")[1]


def info_section(html, title):
    start = html.index(f'<h2 class="info__title">{title}</h2>')
    return text_of(html[start : html.index("</details>", start)])


SHOP_INFO = {
    "delivery_info": "We deliver <b>in Kochi</b>.",
    "ways_to_pay": "Test ways to pay",
    "returns_info": "Test returns text",
    "return_shipping": "Test return cost",
}


@pytest.mark.django_db
@samples_only
def test_blank_information_is_marked_for_the_client(client, settings):
    settings.SHOW_SAMPLE_CONTENT = True
    html = main(get(client, f"/product/{ALMIRAH}/"))
    delivery = info_section(html, "Delivery")
    assert "Delivery charge: ₹1,500 an order Sample" in delivery
    assert "For the client to fill in: Delivery and installation Ways to pay" in delivery
    returns = info_section(html, "Returns and warranty")
    assert "Returns, refunds and exchange Cost of return shipping This product's warranty" in (
        returns.replace("&#x27;", "'")
    )
    assert "Country of origin" in info_section(html, "Product details")


def as_production(monkeypatch, settings, **details):
    """A real product on production, as from S2: the sample page with sample content off."""
    settings.SHOW_SAMPLE_CONTENT = True
    products = sample.sample_products()
    real = sample.product_page

    def product_page(slug, found=None):
        page = real(slug, products)
        for name, value in details.items():
            setattr(page, name, value)
        return page

    def photo(name, alt=""):
        """The product's own photo: sample pictures never show on production."""
        url = "/media/products/photo.jpg"
        return {"url": url, "srcset": f"{url} 900w", "width": 900, "height": 900, "alt": alt}

    monkeypatch.setattr(sample, "product_page", product_page)
    monkeypatch.setattr("catalog.sample.picture", photo)
    settings.SHOW_SAMPLE_CONTENT = False


@pytest.mark.django_db
@samples_only
def test_blank_information_is_hidden_on_production(client, settings, monkeypatch):
    as_production(monkeypatch, settings)
    html = main(get(client, f"/product/{ALMIRAH}/"))
    assert info_section(html, "Delivery").endswith("Delivery is worked out at checkout.")
    for gone in ("Returns and warranty", "Product details", "For the client", "₹1,500 an order"):
        assert gone not in html, gone
    assert "price__mrp" not in html


@pytest.mark.django_db
@samples_only
def test_information_from_settings_and_the_product(
    client, settings, monkeypatch, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        fill_settings(**SHOP_INFO)
    as_production(
        monkeypatch, settings, warranty="Test warranty", origin="Test country", importer="Test name"
    )
    html = main(get(client, f"/product/{ALMIRAH}/"))
    delivery = info_section(html, "Delivery")
    assert "We deliver &lt;b&gt;in Kochi&lt;/b&gt;." in delivery
    assert "Ways to pay Test ways to pay" in delivery
    returns = info_section(html, "Returns and warranty")
    assert (
        "Test returns text Cost of return shipping Test return cost Warranty Test warranty"
        in returns
    )
    details = info_section(html, "Product details")
    assert "Country of origin Test country Importer Test name" in details


# ---------- You may also like ----------


@pytest.mark.django_db
def test_related_products_from_the_same_sub_category(client):
    product = sample.get_product(SOFA_CREAM)
    related = sample.related_products(product)
    same = {p.name for p in sample.sample_products() if p.sub == product.sub}
    assert 0 < len(related) <= 8
    assert {card["name"] for card in related} <= same - {product.name}
    html = main(get(client, f"/product/{SOFA_CREAM}/"))
    rail = html[
        html.index('<ul class="rail"') : html.index("</ul>", html.index('<ul class="rail"'))
    ]
    assert rail.count('<article class="product-card">') == len(related)
    assert f'href="/product/{SOFA_CREAM}/"' not in rail
    assert '<h2 id="related-title">You may also like</h2>' in html
    assert 'aria-controls="related-list"' in html and "data-rail-buttons" in html


def test_related_products_stop_at_eight():
    product = sample.get_product("three-seater-fabric-sofa-grey")
    assert len(sample.related_products(product, limit=3)) == 3
    assert all(len(sample.related_products(p)) <= 8 for p in sample.sample_products())


@pytest.mark.django_db
def test_help_section_follows(client):
    html = main(get(client, f"/product/{ALMIRAH}/"))
    assert '<h2 id="product-help">Not sure what fits?</h2>' in html


# ---------- No invented claims ----------

INVENTED = [
    r"\brating",
    r"\breviews?\b",
    r"\bbest ?sellers?\b",
    r"\bonly \d+ left\b",
    r"\bEMI\b",
    r"\b\d+\s*days?\b",
    r"\b\d+\s*(years?|months?)\b",
    r"\bwarranty of\b",
    r"\bguarantee",
    r"\bfree delivery\b",
]


@pytest.mark.django_db
def test_no_invented_claims_on_any_product_page(client, settings, whatsapp):
    settings.SHOW_SAMPLE_CONTENT = True
    for product in sample.sample_products():
        html = get(client, f"/product/{product.slug}/")
        text = (
            text_of(main(html))
            + " "
            + " ".join(re.findall(r"<script[^>]*>(.*?)</script>", html, flags=re.S))
        )
        for pattern in INVENTED:
            assert not re.search(pattern, text, flags=re.I), (product.slug, pattern)


# ---------- Ids, ui and docs ----------


@pytest.mark.django_db
@pytest.mark.parametrize("slug", [ALMIRAH, SOFA_CREAM, LAMP])
def test_ids_are_unique_and_every_reference_exists(client, slug):
    from collections import Counter

    page = parse(get(client, f"/product/{slug}/"))
    assert [name for name, count in Counter(page.ids).items() if count > 1] == []
    assert set(page.labelled_by) <= set(page.ids)


@pytest.mark.django_db
def test_ui_preview_shows_the_product_page(client, settings):
    settings.DEBUG = True
    html = get(client, "/ui/")
    assert '<h2 id="ui-product">Product page</h2>' in html
    assert '<h2 class="product__name">Two door steel almirah with locker</h2>' in html
    assert html.count("<h1") == 1
    assert '<div class="buy-bar buy-bar--static">' in html
    assert 'id="ui-colours-label"' in html


def test_design_doc_has_the_product_page():
    design = (Path(django_settings.BASE_DIR) / "docs" / "DESIGN.md").read_text(encoding="utf-8")
    assert (
        "### 8.6 Product page" in design
        and "**No Buy Now** until the cart and checkout exist (S3)." in design
    )


# ---------- Redesign of the top and bottom (22 December 2026) ----------


def media_free_css():
    """product.css without comments and without the blocks that apply only from a minimum
    width: what a 320 px screen gets."""
    text = re.sub(r"/\*.*?\*/", "", css(), flags=re.S)
    out, i = [], 0
    while True:
        at = text.find("@media", i)
        if at == -1:
            out.append(text[i:])
            break
        out.append(text[i:at])
        open_at = text.index("{", at)
        depth, j = 1, open_at + 1
        while depth:
            depth += {"{": 1, "}": -1}.get(text[j], 0)
            j += 1
        condition = text[at:open_at]
        if "min-width" not in condition:
            out.append(text[open_at + 1 : j - 1])
        i = j
    return re.sub(r"\s+", " ", "".join(out))


def blocks(selector, rules=None):
    """Every declaration block whose selector is exactly `selector`."""
    if rules is None:
        rules = re.sub(r"\s+", " ", re.sub(r"/\*.*?\*/", "", css(), flags=re.S))
    found = re.findall(r"(?:^|[{};] )" + re.escape(selector) + r" \{ ([^}]*)\}", rules)
    assert found, selector
    return " ".join(found)


def test_two_equal_columns_40_px_apart():
    rules = re.sub(r"\s+", " ", css())
    assert "--product-gap: 2.5rem;" in rules
    assert "grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: var(--product-gap);" in rules
    # The picture column sticks under the header; the details column does not.
    gallery = blocks(".product__gallery")
    assert "position: sticky;" in gallery and "z-index: 2;" in gallery
    assert "top: calc(var(--header-fixed-height) + var(--space-5));" in gallery
    assert "product__sticky" not in css() and rules.count("position: sticky;") == 1


@pytest.mark.django_db
def test_thumbnail_row_markup(client):
    html = main(get(client, f"/product/{ALMIRAH}/"))
    thumbs = html[html.index('<div class="thumbs" data-thumbs>') :]
    thumbs = thumbs[: thumbs.index("</div>")]
    assert '<ul class="thumbs__list" aria-label="Pictures" data-thumbs-list>' in thumbs
    assert thumbs.count('class="gallery__thumb" type="button"') == 4
    # 32 px buttons at the row's ends: hidden until the row does not fit.
    assert (
        '<button class="thumbs__step thumbs__step--prev" type="button" hidden disabled '
        'data-thumbs-step="-1">' in thumbs
    )
    assert (
        '<button class="thumbs__step thumbs__step--next" type="button" hidden data-thumbs-step="1">'
        in thumbs
    )
    assert '<span class="visually-hidden">Previous thumbnails</span>' in thumbs
    assert '<span class="visually-hidden">Next thumbnails</span>' in thumbs


def test_thumbnail_sizes_and_states():
    assert "width: 5.5rem; height: 5.5rem;" in blocks(".gallery__thumb")  # 88 px
    assert "flex: 0 0 5.5rem;" in blocks(".thumbs__list > li")
    assert "gap: var(--space-2);" in blocks(".thumbs__list")  # 8 px
    assert "border: 2px solid var(--color-navy);" in blocks('.gallery__thumb[aria-current="true"]')
    step = blocks(".thumbs__step")
    assert "width: 2rem; height: 2rem;" in step and "border: 1px solid var(--color-ink);" in step
    # 32 px to see, 44 px to tap.
    assert "inset: calc(-0.375rem - 1px);" in blocks(".thumbs__step::after")
    assert "cursor: not-allowed;" in blocks(".thumbs__step:disabled")
    script = js()
    assert (
        "thumb.tabIndex = i === galleryIndex ? 0 : -1;" in script
    )  # only the current one is tabbed to
    assert 'event.key === "ArrowRight"' in script and 'event.key === "Home"' in script
    assert "scrollIntoRow(thumbList, thumbs[galleryIndex].parentNode, true)" in script
    assert "var sliding = room > 1;" in script
    assert "dragScroll(thumbList);" in script


@pytest.mark.django_db
def test_main_picture_buttons_and_fade(client):
    html = main(get(client, f"/product/{ALMIRAH}/"))
    assert (
        '<button class="gallery__step gallery__step--prev" type="button" hidden '
        'data-gallery-step="-1">' in html
    )
    assert '<span class="visually-hidden">Previous picture</span>' in html
    assert html.count('class="gallery__slide is-current"') == 1
    rules = re.sub(r"\s+", " ", css())
    assert (
        ".gallery__main:hover .gallery__step, .gallery__step:focus-visible { opacity: 1; }" in rules
    )
    # Stacked from 901 px; the chosen picture fades in (--motion-fast is 0 with reduced motion).
    assert "grid-area: 1 / 1;" in blocks(".gallery.is-ready .gallery__slide")
    assert "transition: opacity var(--motion-fast) ease;" in blocks(
        ".gallery.is-ready .gallery__slide.is-current"
    )
    tokens = (STATIC / "css" / "tokens.css").read_text(encoding="utf-8")
    assert "--motion-fast: 160ms;" in tokens and "--motion-fast: 0ms;" in tokens


@pytest.mark.django_db
@samples_only
def test_zoom_uses_the_largest_picture_file(client):
    html = main(get(client, f"/product/{ALMIRAH}/"))
    buttons = re.findall(r'<button class="gallery__open"[^>]+>', html)
    assert len(buttons) == 4
    for button in buttons:
        src = re.search(r'data-zoom-src="([^"]+)"', button).group(1)
        width = int(re.search(r'data-zoom-width="(\d+)"', button).group(1))
        height = int(re.search(r'data-zoom-height="(\d+)"', button).group(1))
        name = src.split("/static/images/sample/")[1]
        full_width, full_height, smaller = home_sample.PICTURES[name]
        assert (width, height) == (full_width, full_height)
        assert width > max(smaller)
    # The panel and the lens are decorative and never take focus.
    assert '<div class="gallery__zoom" aria-hidden="true" hidden data-zoom-panel></div>' in html
    assert '<span class="gallery__lens" aria-hidden="true" hidden data-zoom-lens></span>' in html


def test_zoom_setup_and_when_it_is_off():
    script = js()
    # A fixed zoom, set once; no cut-off any more.
    assert script.count("var ZOOM = 2.5;") == 1
    assert "MIN_ZOOM" not in script and "width / shownWidth" not in script
    # Mouse only, from 901 px, never with reduced motion.
    assert '"(min-width: 56.3125em) and (hover: hover) and (pointer: fine)"' in script
    assert "if (!mouseScreen.matches || reducedMotion.matches || !lens || !panel) return null;" in (
        script
    )
    assert 'if (event.pointerType !== "mouse") return;' in script
    # The lens is the panel's size / 2.5 (the panel is the main picture's size), kept
    # inside the picture; the panel's background is 2.5x the shown picture.
    assert "var lensSize = box.width / ZOOM;" in script
    assert "scale: ZOOM," in script
    assert "lensWidth: Math.min(lensSize, shownWidth)," in script
    assert "z.x, z.x + z.width - z.lensWidth" in script
    assert (
        'panel.style.backgroundSize = z.width * z.scale + "px " + z.height * z.scale + "px";'
        in (script)
    )
    assert 'src: button.getAttribute("data-zoom-src"),' in script
    assert 'button.addEventListener("pointerleave", hideZoom);' in script
    assert "onChange(reducedMotion, hideZoom);" in script
    # A click still opens the viewer.
    assert 'button.addEventListener("click", hideZoom);' in script
    rules = re.sub(r"\s+", " ", css())
    assert ".gallery__zoom { display: none; }" in rules  # below 901 px
    panel = blocks(".gallery__zoom")
    assert "left: calc(100% + var(--product-gap));" in panel and "top: 0;" in panel
    # The same size as the main picture, which is capped by the screen height.
    assert "width: min(100%, var(--gallery-max));" in panel
    assert "max-width: var(--gallery-max);" in blocks(".product__gallery .gallery")
    # Placed from the sticky picture column, so it stays level with the main picture.
    assert "position: static;" in blocks(".product__gallery .gallery")
    assert "aspect-ratio: 1 / 1;" in panel and "pointer-events: none;" in panel
    assert "image-rendering: auto;" in panel and "image-rendering: pixelated" not in css()
    assert "pointer-events: none;" in blocks(".gallery__lens")


def lens_for(panel_size, picture_width, picture_height):
    """The lens the gallery script draws: the panel's size / 2.5, never bigger than the
    picture shown."""
    side = panel_size / 2.5
    return round(min(side, picture_width), 1), round(min(side, picture_height), 1)


def test_fixed_zoom_and_lens_size():
    # Any picture, any width: the panel shows the lens's area at 2.5x.
    assert lens_for(640, 640, 640) == (256, 256)
    assert lens_for(480, 480, 480) == (192, 192)
    # A wide picture in the square frame (1100 x 820 shown 640 x 477): the lens still fits.
    assert lens_for(640, 640, 477) == (256, 256)
    assert lens_for(640, 640, 200) == (256, 200)
    design = (Path(django_settings.BASE_DIR) / "docs" / "DESIGN.md").read_text(encoding="utf-8")
    assert "The zoom is **fixed at 2.5×** (`ZOOM = 2.5` in `product.js`)" in design
    assert "There is no cut-off: the lens shows whenever the zoom is on." in design
    assert "**Real product photos must be at least 2000 px square for the zoom to work**" in design
    assert "1.3×" not in design and "1.5×" not in design


@pytest.mark.django_db
@samples_only
def test_viewer_markup_track_and_top_bar(client):
    html = main(get(client, f"/product/{ALMIRAH}/"))
    viewer = html[html.index("<dialog") : html.index("</dialog>")]
    bar = viewer[
        viewer.index('<div class="viewer__bar">') : viewer.index('<div class="viewer__stage"')
    ]
    # "2 / 4" at the left, the hint, the close button at the right.
    assert (
        bar.index('class="viewer__count"')
        < bar.index("viewer__hint")
        < bar.index("data-viewer-close")
    )
    assert (
        '<p class="viewer__count" aria-live="polite"><span class="visually-hidden">Picture '
        "</span><span data-viewer-index>1</span> / 4</p>" in bar
    )
    assert '<p class="viewer__hint" aria-hidden="true" hidden data-viewer-hint>' in bar
    assert "Pinch or double-tap to zoom" in bar and "Double-click to zoom" in bar
    assert '<button class="icon-button viewer__close" type="button" data-viewer-close>' in bar
    # One slide per picture on a track; only the first is read out until it changes.
    assert '<div class="viewer__stage" data-viewer-stage>' in viewer
    assert '<ul class="viewer__track" data-viewer-track>' in viewer
    assert viewer.count('<li class="viewer__slide"') == 4
    assert viewer.count('<li class="viewer__slide" aria-hidden="true">') == 3
    # The largest files, the same as the hover zoom's; no srcset.
    zoom_files = re.findall(r'data-zoom-src="([^"]+)"', html)
    viewer_files = re.findall(r'<img class="viewer__picture" src="([^"]+)"', viewer)
    assert viewer_files == zoom_files and "srcset" not in viewer
    assert viewer.count('draggable="false" data-viewer-picture') == 4


def test_viewer_zoom_limits_and_gestures():
    script = js()
    assert "var MAX_ZOOM = 4;" in script and "var TAP_ZOOM = 2.5;" in script
    assert "var CLOSE_DRAG = 120;" in script
    for part in (
        "view.scale = clamp(scale, 1, MAX_ZOOM);",  # 1x to 4x
        "zoomAt((gesture.scale * p.distance) / gesture.distance, p.x, p.y);",  # between fingers
        "zoomAt(view.scale > 1 ? 1 : TAP_ZOOM, clientX, clientY);",  # double-tap and back
        "now - lastTap.time < 300",
        'stage.addEventListener("dblclick"',
        "keepInside();",  # dragged only inside its edges
        'else gesture.mode = Math.abs(dx) >= Math.abs(dy) ? "swipe" : "drop";',
        "placeTrack(end ? dx * 0.3 : dx, false);",  # the next picture follows the finger
        "Math.abs(dx) > stage.clientWidth / 3 || quick",
        "if (dy > CLOSE_DRAG || flick) {",  # swipe down closes
        "fade(1 - Math.min(down / 400, 0.7));",  # the background fades while dragged
        "view = { scale: 1, x: 0, y: 0 };",  # the zoom resets on every picture
        'if (apart <= 1 || apart === count - 1) img.loading = "eager";',  # neighbours load
    ):
        assert part in script, part
    assert "cursor: grab;" in blocks(".viewer__stage.is-zoomed .viewer__picture")


def test_viewer_history_scroll_lock_and_focus():
    script = js()
    # Opening adds a history entry; Back (popstate) closes; any other close goes back.
    assert 'window.history.pushState({ qncViewer: true }, "");' in script
    assert 'window.addEventListener("popstate", function () {' in script
    popstate = script[script.index('window.addEventListener("popstate"') :]
    assert "if (viewer.open) viewer.close();" in popstate[:200]
    close = script[script.index('viewer.addEventListener("close"') :]
    close = close[: close.index("// The phone's Back button.")]
    assert "window.history.back();" in close and "inHistory = false;" in close
    # The page is locked and put back at the same place; focus returns.
    # The shared lock in site.js (also used by the log in pop-up).
    site = (STATIC / "js" / "site.js").read_text(encoding="utf-8")
    assert 'document.body.style.top = -savedScroll + "px";' in site
    assert "window.scrollTo(0, savedScroll);" in site
    assert "window.QNCScrollLock.lock();" in script
    assert 'root.classList.add("has-viewer");' in script
    assert "unlockPage();" in close and "window.QNCScrollLock.unlock();" in script
    assert "target.focus({ preventScroll: true });" in close
    base = (STATIC / "css" / "base.css").read_text(encoding="utf-8")
    lock = "html.has-scroll-lock body { position: fixed; right: 0; left: 0; overflow: hidden; }"
    assert lock in base
    # The entry is added before the page is locked, so it keeps the page's place.
    opening = script[script.index("var openViewer = function") :]
    assert opening.index("pushState") < opening.index("lockPage();") < opening.index("showModal")


def test_viewer_is_dark_with_white_outlined_buttons():
    viewer = blocks(".viewer")
    assert "background: rgb(26 46 66 / calc(0.96 * var(--viewer-fade)));" in viewer
    tokens = (STATIC / "css" / "tokens.css").read_text(encoding="utf-8")
    assert "--color-deep: #1A2E42;" in tokens  # 26 46 66
    assert "color: var(--color-white);" in viewer and "--focus-color: var(--color-amber);" in viewer
    assert "background: transparent;" in blocks(".viewer::backdrop")
    step = blocks(".viewer__step")
    assert "border: 1px solid var(--color-white);" in step and "display: none;" in step
    rules = re.sub(r"\s+", " ", css())
    assert "@media (min-width: 56.3125em) { .viewer__step { display: grid; }" in rules
    # Opening: a fade and scale-in, only without reduced motion.
    assert (
        "@media screen and (prefers-reduced-motion: no-preference) { .viewer[open] "
        "{ animation: viewer-fade 0.2s ease; }" in rules
    )
    assert "@keyframes viewer-scale { from { transform: scale(0.96); } }" in rules
    assert "opacity: 0;" in blocks(".viewer__hint.is-fading")
    script = js()
    assert '"qnc-viewer-hint"' in script and "}, 2000);" in script


def test_text_sizes():
    rules = re.sub(r"\s+", " ", css())
    tokens = (STATIC / "css" / "tokens.css").read_text(encoding="utf-8")
    for token, size in (
        ("--text-xs", "0.875rem"),
        ("--text-sm", "0.9375rem"),
        ("--text-base", "1.0625rem"),
    ):  # noqa: E501
        assert f"{token}: {size};" in tokens  # 14, 15 and 17 px
    assert "font-size: var(--text-xs);" in blocks(".product-top .breadcrumb ol")  # 14 px
    assert "color: var(--color-muted);" in blocks(".product-top .breadcrumb a")
    name = blocks(".product__name")
    assert "font-size: 1.375rem;" in name and "font-size: 1.75rem;" in name  # 22 / 28 px
    assert "font-weight: 600;" in name and "line-height: 1.25;" in name
    summary = blocks(".product__summary")
    assert "font-size: var(--text-sm);" in summary and "font-size: var(--text-base);" in summary
    assert "color: var(--color-muted);" in summary and "line-height: 1.6;" in summary
    now = blocks(".product__price .price--large .price__now")
    assert "font-size: 1.375rem;" in now and "font-size: 1.625rem;" in now  # 22 / 26 px
    assert "font-weight: 700;" in now
    assert "font-size: 1rem;" in blocks(".product__price .price--large .price__mrp")  # 16 px
    assert "font-size: var(--text-sm);" in blocks(".product__price .price--large .price__off")
    tax = blocks(".product__tax")
    assert "font-size: var(--text-xs);" in tax and "color: var(--color-muted);" in tax
    assert "border-top: 1px solid var(--color-line);" in blocks(".product__block")
    legend = blocks(".options__legend")
    assert "font-size: var(--text-xs);" in legend and "font-weight: 700;" in legend
    assert "font-size: var(--text-sm);" in blocks(".option__label")  # 15 px
    assert "width: 8.25rem; height: 3.25rem;" in blocks(".qty__box")  # 132 x 52 px
    add = blocks(".buy__add")
    assert "flex: 1 1 auto;" in add and "min-height: 3.25rem;" in add
    assert "display: flex;" in blocks(".buy")
    assert "min-height: 3.5rem;" in blocks(".info__summary")  # 56 px rows
    assert "font-size: 1rem;" in blocks(".info__title")  # 16 px
    body = blocks(".info__body")
    assert "font-size: var(--text-sm);" in body and "line-height: 1.7;" in body
    # 14 px is the smallest size anywhere on the page.
    assert not re.search(
        r"font-size: (0\.[0-7]\d*rem|1[0-3]px)",
        rules.replace("font-size: 12px; font-weight: 600; }", ""),
    )  # noqa: E501


@pytest.mark.django_db
@pytest.mark.parametrize("slug, count", [(ALMIRAH, 3), (SOFA_CREAM, 3), (DINING, 2)])
def test_lines_between_the_blocks(client, slug, count):
    html = main(get(client, f"/product/{slug}/"))
    assert html.count('<div class="product__block') == count
    assert '<div class="product__head">' in html


def test_nothing_overflows_at_320_px():
    small = media_free_css()
    limit = 18  # rem: a 320 px screen less two 16 px gutters
    for value, unit in re.findall(
        r"(?<![-\w])(?:width|min-width|flex-basis): ([\d.]+)(rem|px)", small
    ):  # noqa: E501
        assert float(value) / (16 if unit == "px" else 1) <= limit, value + unit
    for value, unit in re.findall(r"flex: \d+ 0 ([\d.]+)(rem|px)", small):
        assert float(value) / (16 if unit == "px" else 1) <= limit, value + unit
    assert "min-width: 0;" in blocks(".product > *")
    assert "overflow-wrap" not in blocks(".product__name")  # wraps only between words
    assert "min-width: 0;" in blocks(".buy__add") and "min-width: 0;" in blocks(".qty__input")
    assert "flex-wrap: wrap;" in blocks(".options__list")
    assert "min-width: 0;" in blocks(".options fieldset")
    # 132 px stepper + 12 px gap + Add to cart in the 288 px left at 320 px.
    assert "gap: var(--space-3);" in blocks(".buy")


@pytest.mark.django_db
def test_key_features(client, settings):
    settings.SHOW_SAMPLE_CONTENT = True
    html = main(get(client, f"/product/{ALMIRAH}/"))
    section = html[html.index(">Key features</h2>") :]
    section = section[: section.index("</details>")]
    for line in sample.product_page(ALMIRAH).key_features:
        assert f"<li>{line}</li>" in section
    assert 3 <= len(sample.product_page(ALMIRAH).key_features) <= 5
    # Products without features have no section.
    assert "Key features" not in get(client, f"/product/{DINING}/")
    data_model = (Path(django_settings.BASE_DIR) / "docs" / "DATA_MODEL.md").read_text(
        encoding="utf-8"
    )
    assert "| key_features | text, blank | **S2 addition**" in data_model


def test_sample_key_features_describe_the_item_only():
    pages = [sample.product_page(slug) for slug in sample.PRODUCT_DETAILS]
    lines = [line for page in pages for line in page.key_features]
    assert lines
    for line in lines:
        assert not re.search(r"\d+\s*(years?|months?)|certif|award|guarantee|ISI", line, flags=re.I)


@pytest.mark.django_db
def test_related_slider_markup(client):
    html = main(get(client, f"/product/{ALMIRAH}/"))
    page = sample.product_page(ALMIRAH)
    section = html[html.index('<section class="container section related"') :]
    section = section[: section.index("</section>")]
    assert '<h2 id="related-title">You may also like</h2>' in section
    assert (
        '<a class="section-heading__link" href="/shop/steel/two-door-almirahs/">View all'
        f'<span class="visually-hidden"> {page.sub_name}</span></a>'
    ) in section
    assert '<div class="related__buttons" hidden data-rail-buttons>' in section
    assert (
        '<button class="related__button related__button--prev" type="button" data-rail-step="-1" '
        'aria-controls="related-list" disabled>' in section
    )
    assert '<span class="visually-hidden">Next products</span>' in section
    # The buttons come after the row, so on phones they sit under it.
    assert section.index("</ul>") < section.index("data-rail-buttons")


def test_related_cards_per_view():
    rules = re.sub(r"\s+", " ", css())
    assert (
        ".rail { display: grid; grid-auto-columns: "
        "max(calc((100% - 2 * var(--rail-gap)) / 2.25), 9.5rem);" in rules
    )
    assert (
        "@media (min-width: 43.8125em) { .rail { grid-auto-columns: "
        "calc((100% - 2 * var(--rail-gap)) / 3); } }" in rules
    )  # 3 from 701 px
    assert (
        "@media (min-width: 56.3125em) { .rail { grid-auto-columns: "
        "calc((100% - 3 * var(--rail-gap)) / 4); } }" in rules
    )  # 4 from 901 px
    assert (
        "@media (max-width: 24.9375em) { .rail { grid-auto-columns: "
        "calc((100% - var(--rail-gap)) / 1.5); } }" in rules
    )  # 1 and a half below 400 px
    assert 43.8125 * 16 == 701 and 56.3125 * 16 == 901 and 24.9375 * 16 == 399


def test_related_leaves_out_what_cannot_be_bought():
    for product in sample.sample_products():
        for card in sample.related_products(product):
            assert sample.product_page(card["url"].strip("/").split("/")[-1]).default.available
    lamp_sub = sample.get_product(LAMP)
    others = [p for p in sample.sample_products() if p.sub == lamp_sub.sub and p.slug != LAMP]
    assert others and all(
        "/product/" + LAMP + "/" not in [c["url"] for c in sample.related_products(p)]
        for p in others
    )


@pytest.mark.django_db
def test_related_cards_have_the_icon_button(client):
    html = client.get("/product/two-door-steel-almirah-with-locker/").content.decode()
    section = html[html.index('<section class="container section related"') :]
    section = section[: section.index("</section>")]
    cards = re.findall(r'<article class="product-card">.*?</article>', section, re.S)
    assert cards
    for card in cards:
        name = re.search(r'class="product-card__link" href="[^"]+">([^<]+)</a>', card)[1]
        assert '<div class="product-card__body">' in card
        if "card-action__button--add" in card:
            assert f'aria-label="Add {name} to cart"' in card
            assert '<form class="card-action" method="post" action="/cart/add/" data-card-add>' in (
                card
            )
            assert 'name="from"' not in card  # adds from a product page go to the cart page
        else:
            assert f'aria-label="Choose options for {name}"' in card
    # No full-width button left in the row.
    assert "btn " not in section.split('<div class="related__buttons"')[0].split("<ul")[1]
    script = js()
    assert 'document.querySelectorAll("[data-rail] [data-card-add]").forEach(' in script
    assert 'addToCart(form.querySelector("button"), form);' in script


def test_related_buttons_place_and_behaviour():
    rules = re.sub(r"\s+", " ", css())
    phones = blocks(".related__buttons", media_free_css())
    assert "justify-content: flex-end;" in phones  # under the row, at the right
    assert "width: var(--tap-size); height: var(--tap-size);" in blocks(
        ".related__button", media_free_css()
    )  # noqa: E501
    assert "top: var(--rail-middle, 35%);" in rules  # beside the row, level with the pictures
    assert (
        ".related.is-sliding .related__slider { padding-inline: calc(var(--tap-size) + var(--space-3)); }"  # noqa: E501
        in rules
    )
    script = js()
    assert "railButtons.hidden = !sliding;" in script
    assert 'related.classList.toggle("is-sliding", sliding);' in script
    assert "return first ? first.getBoundingClientRect().width + gap : rail.clientWidth;" in script
    assert "if (railButtons.hidden) return;" in script  # no arrow keys when it does not slide
    assert "dragScroll(rail);" in script


@pytest.mark.django_db
@samples_only
def test_related_with_few_products_shows_without_buttons(client, monkeypatch):
    real = sample.related_products
    monkeypatch.setattr(sample, "related_products", lambda product: real(product)[:2])
    html = main(get(client, f"/product/{ALMIRAH}/"))
    assert "You may also like" in html
    assert html.count('<article class="product-card">') == 2
    # The buttons start hidden; product.js shows them only when the cards do not fit.
    assert '<div class="related__buttons" hidden data-rail-buttons>' in html

    monkeypatch.setattr(sample, "related_products", lambda product: [])
    html = main(get(client, f"/product/{ALMIRAH}/"))
    assert "You may also like" not in html and "data-rail" not in html


@pytest.mark.django_db
def test_no_shop_extras(client, settings):
    # No EMI, dispatch dates, wishlist hearts, "New" badges or share counts.
    settings.SHOW_SAMPLE_CONTENT = True
    for slug in (ALMIRAH, SOFA_CREAM, DINING, LAMP):
        html = main(get(client, f"/product/{slug}/"))
        assert not re.search(r"\b(emi|dispatch\w*|wishlist|shares?|new)\b", text_of(html), re.I)
        assert "heart" not in html and "badge" not in html


@pytest.mark.django_db
def test_ui_preview_shows_the_new_parts(client, settings):
    settings.DEBUG = True
    html = get(client, "/ui/")
    assert '<div class="thumbs" data-thumbs>' in html
    assert '<h2 id="ui-related-title">You may also like</h2>' in html
    assert 'aria-controls="ui-related-list"' in html
    assert ">Key features</h2>" in html


@pytest.mark.django_db
def test_sections_are_in_the_details_column_under_the_buy_block(client):
    html = main(get(client, f"/product/{ALMIRAH}/"))
    details = html[html.index('<div class="product__details">') : html.index("data-rail")]
    # Phones keep this order too: pictures, details, buy block, sections.
    assert html.index('<div class="product__gallery">') < html.index(
        '<div class="product__details">'
    )
    order = [
        details.index(part)
        for part in (
            '<div class="product__buy">',
            "data-buy>",
            '<div class="product-info">',
            ">Description</h2>",
            ">Key features</h2>",
            ">Dimensions</h2>",
            ">Material and care</h2>",
            ">Returns and warranty</h2>",
        )
    ]
    assert order == sorted(order)
    rules = re.sub(r"\s+", " ", css())
    assert ".info { border-bottom: 1px solid var(--color-line); }" in rules  # full column width
    # Dimensions: table and drawing side by side only while the column is full width.
    assert "@media (min-width: 43.75em) and (max-width: 56.25em) { .dims {" in rules


def test_gallery_never_taller_than_the_screen():
    gallery = blocks(".product__gallery")
    assert (
        "--gallery-max: max(20rem, calc(100vh - var(--header-fixed-height) - 3rem - 6.25rem));"
        in gallery
    )


@pytest.mark.django_db
def test_ui_preview_has_the_sections_in_the_details_column(client, settings):
    settings.DEBUG = True
    html = get(client, "/ui/")
    details = html[html.index('<div class="product__details">') :]
    details = details[: details.index('<div class="product-info">') + 30]
    assert '<div class="product__buy">' in details


# ---------- Phones and tablets: line indicators, no thumbnails ----------


def test_no_thumbnails_below_901_px():
    rules = re.sub(r"\s+", " ", re.sub(r"/\*.*?\*/", "", css(), flags=re.S))
    assert "@media (max-width: 56.25em) { .thumbs { display: none; } }" in rules
    # display: none takes the thumbnails and their buttons out of the Tab order too. It is
    # the last .thumbs rule a phone gets, so nothing shows them again.
    small = media_free_css()
    assert small[small.rindex(".thumbs { ") :].startswith(".thumbs { display: none; }")


@pytest.mark.django_db
def test_line_indicators_are_labelled_buttons(client):
    html = main(get(client, f"/product/{ALMIRAH}/"))
    lines = html[html.index('<div class="gallery__lines"') :]
    lines = lines[: lines.index("</div>")]
    assert '<div class="gallery__lines" hidden data-gallery-lines>' in lines
    buttons = re.findall(r'<button class="gallery__line"[^>]*>', lines)
    assert len(buttons) == 4
    assert (
        '<button class="gallery__line" type="button" data-gallery-line="0" '
        'aria-label="Show picture 1 of 4" aria-current="true">' == buttons[0]
    )
    assert 'aria-label="Show picture 4 of 4">' in buttons[3]
    assert lines.count('<i aria-hidden="true"></i>') == 4
    # Not for a single picture.
    assert "gallery__lines" not in main(get(client, f"/product/{SOFA_CREAM}/"))


def test_line_indicator_sizes_and_states():
    line = blocks(".gallery__line")
    assert "width: var(--tap-size); height: var(--tap-size);" in line  # 44 px to tap
    mark = blocks(".gallery__line i")
    assert "width: 24px; height: 3px;" in mark and "background: var(--color-line);" in mark
    assert "background: var(--color-navy);" in blocks('.gallery__line[aria-current="true"] i')
    rules = re.sub(r"\s+", " ", css())
    assert (
        "@media (min-width: 56.3125em) { .gallery__lines { display: none !important; } }" in rules
    )
    script = js()
    assert "if (lineBox) lineBox.hidden = false;" in script
    assert 'choose(Number(line.getAttribute("data-gallery-line")));' in script
    assert 'line.setAttribute("aria-current", "true");' in script


def test_page_swipe_never_blocks_scrolling():
    # The main picture is a native scroll-snap row; only the viewer turns touch handling off.
    rules = re.sub(r"\s+", " ", re.sub(r"/\*.*?\*/", "", css(), flags=re.S))
    assert rules.count("touch-action") == 1
    assert "touch-action" not in blocks(".gallery__slides")
    assert "overflow-x: auto;" in blocks(".gallery__slides")


@pytest.mark.django_db
def test_ui_preview_mentions_the_phone_viewer(client, settings):
    settings.DEBUG = True
    html = get(client, "/ui/")
    assert "line indicators" in html and "The phone&#x27;s Back button closes it." not in html
    assert "The phone's Back button closes it." in html
    assert '<div class="gallery__lines" hidden data-gallery-lines>' in html
