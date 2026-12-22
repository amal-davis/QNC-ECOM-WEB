"""The product page (S1, PRD page 7, docs/DESIGN.md "Product page"): /product/<slug>/.
Products come from catalog.sample until S2."""

import json
import re
from pathlib import Path
from urllib.parse import quote

import pytest
from django.conf import settings as django_settings
from django.urls import reverse

from catalog import sample
from core import home_sample
from core.models import SiteSettings
from core.tests.test_ui import fill_settings, parse

STATIC = Path(django_settings.BASE_DIR) / "static"
ALMIRAH = "two-door-steel-almirah-with-locker"
BED = "sheesham-wood-bed-with-headboard"
SOFA_CREAM = "three-seater-fabric-sofa-cream"
LAMP = "brass-floor-lamp-with-fabric-shade"  # Out of stock.
DINING = "four-seater-wooden-dining-set"  # Made to order.
WHATSAPP = "+91 94000 00000"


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
    return (STATIC / "css" / "product.css").read_text(encoding="utf-8")


def js():
    return (STATIC / "js" / "product.js").read_text(encoding="utf-8")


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
def test_home_cards_link_to_product_pages(client):
    html = get(client, "/")
    links = re.findall(r'<a class="product-card__link" href="([^"]+)">', html)
    assert links == [f"/product/{slug}/" for slug in home_sample.FEATURED]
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
    assert '<p class="price price--large">' in html
    assert '<span class="price__off">30% off</span>' in html
    assert '<p class="product__tax">Inclusive of all taxes</p>' in html
    assert '<p class="product__in">In stock</p>' in html
    assert 'aria-live="polite" data-announce' in html
    assert ">Add to cart</button>" in html and 'class="btn btn--dark btn--block"' in html
    # No Buy Now until the cart and checkout exist (S3).
    assert "Buy now" not in html and "Buy Now" not in html


# ---------- Variants ----------


@pytest.mark.django_db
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
@pytest.mark.parametrize("show_samples", [True, False])
def test_sample_mrps_follow_show_sample_content(client, settings, show_samples):
    settings.SHOW_SAMPLE_CONTENT = show_samples
    html = main(get(client, f"/product/{ALMIRAH}/"))
    assert ("price__mrp" in html) is show_samples
    assert ("% off" in html) is show_samples
    data = variant_data(get(client, f"/product/{ALMIRAH}/"))
    assert bool(data[1]["mrp"]) is show_samples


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
    assert (
        '<p class="gallery__count" aria-hidden="true"><span data-gallery-index>1</span> / 4</p>'
        in gallery
    )
    # Every picture keeps its size while loading; only the first loads first.
    images = re.findall(r"<img [^>]+>", gallery)
    assert all('width="' in img and 'height="' in img for img in images)
    assert sum('fetchpriority="high"' in img for img in images) == 1
    assert 'alt="Two door steel almirah with locker"' in images[0]


def test_gallery_frame_is_square_and_never_crops():
    rules = re.sub(r"\s+", " ", css())
    assert ".gallery__slide { flex: 0 0 100%; aspect-ratio: 1 / 1;" in rules
    assert ".gallery .pic { object-fit: contain; }" in rules
    assert "4 / 3" not in rules
    # Sideways swipes are left to the browser, so they never block page scrolling.
    assert "touch-action" not in rules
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
    assert (
        viewer.count("data-viewer-picture") == 4 and viewer.count("data-viewer-picture hidden") == 3
    )
    assert 'aria-controls="viewer"' in html
    script = js()
    assert "viewer.showModal()" in script and '"ArrowRight"' in script and '"ArrowLeft"' in script
    assert "target.focus(" in script


# ---------- Quantity, Add to cart and the buy bar ----------


@pytest.mark.django_db
def test_quantity_and_add_to_cart_markup(client):
    html = main(get(client, f"/product/{ALMIRAH}/"))
    assert '<form class="buy" action="/cart/" method="get" data-buy>' in html
    assert (
        'id="quantity" name="quantity" type="number" inputmode="numeric" min="1" max="10"' in html
    )
    assert '<label class="qty__label" for="quantity">Quantity</label>' in html
    added = html[
        html.index('<section class="added"') : html.index(
            "</section>", html.index('<section class="added"')
        )
    ]
    assert 'aria-labelledby="added-title" tabindex="-1" hidden data-added' in added
    assert "Added to cart" in added
    assert '<a class="btn btn--dark" href="/cart/">View cart</a>' in added
    assert "Continue shopping</button>" in added


def test_cart_count_is_kept_for_the_visit_only():
    site = (STATIC / "js" / "site.js").read_text(encoding="utf-8")
    assert "window.sessionStorage" in site and "localStorage" not in site
    assert "window.QNCCart = {" in site
    assert "cart.set(cart.get() + readQuantity())" in js()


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
        r'<details class="info__item"( open)?>\s*<summary class="info__summary">'
        r'<h2 class="info__title">([^<]+)</h2>',
        html,
    )
    assert titles == [
        (" open", "Description"),
        ("", "Dimensions"),
        ("", "Material and care"),
        ("", "Delivery and installation"),
        ("", "Returns and warranty"),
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
    assert 'Read our <a href="/refund-policy/">refund policy</a>' in html
    assert (
        "<img"
        not in html[html.index('<div class="container product-info">') :].split("</details>")[1]
    )


@pytest.mark.django_db
def test_delivery_section_placeholder_only_on_the_sample_site(client, settings):
    settings.SHOW_SAMPLE_CONTENT = True
    html = main(get(client, f"/product/{ALMIRAH}/"))
    assert "Delivery and installation" in html and "For the client to fill in:" in html
    settings.SHOW_SAMPLE_CONTENT = False
    html = main(get(client, f"/product/{ALMIRAH}/"))
    assert "Delivery and installation" not in html and "For the client to fill in" not in html


@pytest.mark.django_db
def test_delivery_section_shows_the_site_settings_text(client, settings, monkeypatch):
    # SiteSettings.delivery_info is an S2 field: stand in for it here.
    monkeypatch.setattr(SiteSettings, "delivery_info", "We deliver in Kochi.", raising=False)
    settings.SHOW_SAMPLE_CONTENT = False
    html = main(get(client, f"/product/{ALMIRAH}/"))
    assert "Delivery and installation" in html and "<p>We deliver in Kochi.</p>" in html
    assert "For the client to fill in" not in html


@pytest.mark.django_db
def test_warranty_text_only_from_product_data(client, monkeypatch):
    html = main(get(client, f"/product/{ALMIRAH}/"))
    section = html[html.index("Returns and warranty") :]
    section = section[: section.index("</details>")]
    # Only the policy link: no warranty text, because the product has none.
    assert section.count("<p>") == 1
    assert "Read our refund policy for returns and refunds." in text_of(section)

    real = sample.product_page

    def with_warranty(slug):
        page = real(slug)
        page.warranty = "Warranty text from the client."
        return page

    monkeypatch.setattr(sample, "product_page", with_warranty)
    assert "<p>Warranty text from the client.</p>" in get(client, f"/product/{ALMIRAH}/")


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
