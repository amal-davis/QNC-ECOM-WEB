"""The cart page (/cart/) and Add to cart, on the S1 session cart (docs/DESIGN.md §8.7)."""

import itertools
import re
from collections import Counter
from decimal import Decimal
from pathlib import Path

import pytest
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.test import override_settings
from django.urls import reverse

from cart import session_cart
from cart.sample import SAMPLE_CART, sample_tax
from cart.views import cart_lines_context
from catalog import sample
from core.tax import calculate_gst
from core.templatetags.money import inr

STATIC = Path(settings.BASE_DIR) / "static"
ALMIRAH_183 = "STL-0017-183"
ALMIRAH_198 = "STL-0017-198"  # out of stock
LAMP = "ACC-0041-STD"  # the brass floor lamp: out of stock
SOFA = "SOF-0049-STD"
JSON = {"HTTP_ACCEPT": "application/json"}


def css():
    return (STATIC / "css" / "cart.css").read_text(encoding="utf-8")


def js():
    return (STATIC / "js" / "cart.js").read_text(encoding="utf-8")


def page(client, path="/cart/"):
    response = client.get(path)
    assert response.status_code == 200
    return response.content.decode()


def main(html):
    return html[html.index('<main id="main"') : html.index("</main>")]


def skus(html):
    return re.findall(r'data-cart-line="([^"]+)"', html)


def header_count(html):
    return int(re.search(r'class="site-header__cart".*?, (\d+) items?</span>', html, re.S)[1])


def add(client, sku, quantity=1, **extra):
    return client.post("/cart/add/", {"variant": sku, "quantity": str(quantity)}, **extra)


def change(client, **data):
    return client.post("/cart/", data)


# ---------- URLs ----------


def test_urls():
    assert reverse("cart:cart") == "/cart/"
    assert reverse("cart:add") == "/cart/add/"
    assert reverse("cart:checkout") == "/checkout/"


@pytest.mark.django_db
def test_cart_page_is_noindex_with_its_own_template(client):
    response = client.get("/cart/")
    assert response.status_code == 200
    assert "cart/cart.html" in [t.name for t in response.templates]
    html = response.content.decode()
    assert '<meta name="robots" content="noindex">' in html
    assert "<title>Cart | " in html
    assert "cart.css" in html and "js/cart.js" in html
    # Shows session data: never cached.
    assert "no-cache" in response["Cache-Control"]


@pytest.mark.django_db
def test_checkout_is_a_placeholder_until_s3(client):
    response = client.get("/checkout/")
    assert response.status_code == 200
    assert "pages/coming_soon.html" in [t.name for t in response.templates]


@pytest.mark.django_db
def test_add_needs_post(client):
    assert client.get("/cart/add/").status_code == 405


@pytest.mark.django_db
def test_header_and_view_cart_go_to_the_cart(client):
    html = page(client, "/product/two-door-steel-almirah-with-locker/")
    assert '<a class="site-header__cart" href="/cart/">' in html
    assert '<a class="btn btn--dark" href="/cart/">View cart</a>' in html


# ---------- The sample cart and the empty cart ----------


@pytest.mark.django_db
def test_first_open_shows_the_sample_cart(client):
    html = page(client)
    lines = session_cart.sample_lines()
    assert len(lines) == 4 == len(SAMPLE_CART)
    assert skus(html) == [line.variant.sku for line in lines]
    assert skus(html) == [ALMIRAH_183, "WOD-0032-4", SOFA, "WOD-0030-STD"]
    assert [line.quantity for line in lines] == [1, 1, 1, 2]
    assert "(5 items)" in html
    assert header_count(html) == 5


@pytest.mark.django_db
def test_sample_cart_is_used_only_the_first_time(client):
    page(client)
    assert change(client, action="clear").status_code == 302
    html = page(client)
    assert skus(html) == []
    assert '<section class="cart-empty" aria-labelledby="cart-empty-title" data-cart-empty>' in html
    assert header_count(html) == 0


@pytest.mark.django_db
def test_items_added_before_the_first_open_replace_the_sample(client):
    assert add(client, SOFA, 2).status_code == 302
    html = page(client)
    assert skus(html) == [SOFA]
    assert 'value="2" data-cart-qty-input' in html


@pytest.mark.django_db
def test_state_empty_shows_the_empty_cart_without_changing_it(client):
    page(client)
    html = page(client, "/cart/?state=empty")
    assert skus(html) == []
    assert 'class="cart-summary"' not in html and "data-cart-bar" not in html
    assert '<a class="btn btn--dark cart-empty__browse" href="/shop/">Browse products</a>' in html
    assert len(skus(page(client))) == 4


@pytest.mark.django_db
def test_empty_cart(client):
    html = main(page(client, "/cart/?state=empty"))
    empty = html[html.index('<section class="cart-empty"') :]
    assert '<h2 class="cart-empty__title" id="cart-empty-title">Your cart is empty</h2>' in empty
    assert empty.count('<article class="product-card">') == 4
    assert "/shop/" in empty
    assert "(0 items)" not in html  # no count beside "Your cart" when it is empty


@pytest.mark.django_db
@override_settings(SHOW_SAMPLE_CONTENT=False)
def test_without_sample_content_the_cart_stays_empty(client):
    html = page(client)
    assert skus(html) == [] and header_count(html) == 0
    response = add(client, SOFA, **JSON)
    assert response.status_code == 400
    assert response.json()["message"] == (
        "The cart is not open yet. Please ask us about this product."
    )
    assert header_count(page(client, "/")) == 0


@override_settings(SHOW_SAMPLE_CONTENT=False)
def test_sample_tax_codes_never_run_without_sample_content():
    product = sample.get_product("three-seater-fabric-sofa-cream")
    with pytest.raises(ImproperlyConfigured):
        sample_tax(product)


# ---------- Placeholder tax codes ----------


@pytest.mark.parametrize(
    "slug, code",
    [
        ("three-seater-fabric-sofa-cream", "9401"),
        ("teak-wood-dining-chairs", "9401"),
        ("brass-floor-lamp-with-fabric-shade", "9405"),
        ("two-door-steel-almirah-with-locker", "9403"),
        ("four-seater-wooden-dining-set", "9403"),
    ],
)
def test_placeholder_codes(slug, code):
    assert sample_tax(sample.get_product(slug)) == (code, "hsn", Decimal("18"))


def test_every_lamp_is_9405():
    lamps = [p for p in sample.sample_products() if p.sub.endswith("lamps")]
    assert lamps and all(sample_tax(p)[0] == "9405" for p in lamps)


def test_placeholders_are_marked_in_code_and_docs():
    code = (Path(settings.BASE_DIR) / "cart" / "sample.py").read_text(encoding="utf-8")
    assert "SAMPLE PLACEHOLDERS, NOT TAX ADVICE" in code and "PRD D8" in code
    design = (Path(settings.BASE_DIR) / "docs" / "DESIGN.md").read_text(encoding="utf-8")
    assert "**The HSN codes and GST rates are sample placeholders**" in design


# ---------- Money: everything from calculate_gst ----------


def state():
    return settings.SELLER_STATE_CODE


def test_line_totals_and_gst_come_from_calculate_gst():
    lines = session_cart.sample_lines()
    context = cart_lines_context(lines)
    result = calculate_gst([session_cart.tax_line(line) for line in lines], state())
    assert context["subtotal"] == context["total"] == result.total
    assert context["gst_total"] == result.tax_total
    for view, line, gst_line in zip(context["lines"], lines, result.lines, strict=True):
        assert view["line_total"] == gst_line.line_total
        # Prices include GST: the line total is the price on the tag times the quantity.
        assert view["line_total"] == line.variant.price * line.quantity
    assert context["item_count"] == 5


def test_each_line_carries_calculate_gst_for_quantities_1_to_10():
    for line, view in zip(
        session_cart.sample_lines(),
        cart_lines_context(session_cart.sample_lines())["lines"],
        strict=True,
    ):
        totals = [int(n) for n in view["totals"].split(",")]
        gst = [int(n) for n in view["gst"].split(",")]
        assert len(totals) == len(gst) == 10
        for quantity in range(1, 11):
            one = calculate_gst([session_cart.tax_line(line, quantity)], state()).lines[0]
            assert totals[quantity - 1] == int(one.line_total * 100)
            assert gst[quantity - 1] == int((one.cgst + one.sgst + one.igst) * 100)


def test_adding_the_lines_equals_calculate_gst_for_every_quantity():
    """What cart.js does (pick each line's numbers and add them) always equals
    calculate_gst over the whole cart, for every mix of quantities in the sample cart."""
    lines = session_cart.sample_lines()
    views = cart_lines_context(lines)["lines"]
    totals = [[int(n) for n in v["totals"].split(",")] for v in views]
    gst = [[int(n) for n in v["gst"].split(",")] for v in views]
    for quantities in itertools.product(range(1, 11), repeat=len(lines)):
        result = calculate_gst(
            [session_cart.tax_line(line, q) for line, q in zip(lines, quantities, strict=True)],
            state(),
        )
        picked = [q - 1 for q in quantities]
        assert sum(t[i] for t, i in zip(totals, picked, strict=True)) == int(result.total * 100)
        assert sum(g[i] for g, i in zip(gst, picked, strict=True)) == int(result.tax_total * 100)


@pytest.mark.django_db
def test_summary_numbers(client):
    html = main(page(client))
    lines = session_cart.sample_lines()
    result = calculate_gst([session_cart.tax_line(line) for line in lines], state())
    summary = html[html.index('<aside class="cart-summary"') : html.index("</aside>")]
    assert f"<dd data-cart-subtotal>{inr(result.total)}</dd>" in summary
    assert f"<dd data-cart-total>{inr(result.total)}</dd>" in summary
    assert f"Includes GST of <span data-cart-gst-total>{inr(result.tax_total)}</span>" in summary
    assert "(5 items)" in summary
    assert '<dt>Delivery</dt><dd class="cart-summary__muted">Calculated at checkout</dd>' in summary
    assert (
        '<a class="btn btn--dark btn--block cart-summary__checkout" href="/checkout/"'
        " data-cart-checkout>Checkout</a>" in summary
    )
    assert '<a class="cart-summary__continue" href="/shop/">Continue shopping</a>' in summary
    # No coupon field: PRD section 2 puts coupon codes out of scope.
    assert "coupon" not in html.lower()


def test_cart_script_does_no_money_maths():
    code = re.sub(r"/\*.*?\*/", "", js(), flags=re.S)
    code = re.sub(r"//[^\n]*", "", code)
    assert "*" not in code  # no multiplying
    for word in ("rate", "hsn", "gst_rate", "118", "1.18"):
        assert word not in code.lower().replace("data-cart-gst", "")
    assert 'numbers(line, "data-cart-totals")[quantity - 1]' in code
    assert 'numbers(line, "data-cart-gst")[quantity - 1]' in code


# ---------- A line ----------


@pytest.mark.django_db
def test_line_markup(client):
    html = main(page(client))
    lines = re.findall(r'<li class="cart-line" data-cart-line=.*?</li>', html, re.S)
    assert len(lines) == 4
    almirah, chairs, sofa, dining = lines
    assert '<a href="/product/two-door-steel-almirah-with-locker/?variant=STL-0017-183"' in almirah
    assert '<p class="cart-line__variant">183 cm</p>' in almirah
    assert '<p class="cart-line__variant">Set of four</p>' in chairs
    # No ?variant and no variant line for a product without options.
    assert '<a href="/product/three-seater-fabric-sofa-cream/" data-cart-link>' in sofa
    assert "cart-line__variant" not in sofa
    # Made to order only where it applies.
    assert '<p class="cart-line__tag">Made to order</p>' in dining
    assert all("Made to order" not in line for line in (almirah, chairs, sofa))
    # Unit price with MRP and % off.
    assert (
        '<span class="price__now"><span class="visually-hidden">Price </span>₹16,999</span>'
        in almirah
    )
    assert '<s class="price__mrp"><span class="visually-hidden">MRP </span>₹19,499</s>' in almirah
    assert '<span class="price__off">12% off</span>' in almirah
    # Quantity 1 to 10; one less is off at 1.
    assert 'min="1" max="10" step="1" value="1" data-cart-qty-input' in almirah
    assert 'value="-1" aria-controls="qty-STL-0017-183" data-cart-step="-1" disabled' in almirah
    assert 'value="2" data-cart-qty-input' in dining
    assert "<span data-cart-line-total>₹2,49,998</span>" in dining
    # Remove is a POST form with CSRF.
    assert '<input type="hidden" name="action" value="remove">' in almirah
    assert 'name="csrfmiddlewaretoken"' in almirah
    assert (
        'Remove<span class="visually-hidden"> Two door steel almirah with locker</span>' in almirah
    )


@pytest.mark.django_db
def test_ids_are_unique(client):
    html = page(client)
    ids = re.findall(r'\bid="([^"]+)"', html)
    assert [i for i, n in Counter(ids).items() if n > 1] == []


# ---------- Changing the cart without JavaScript ----------


@pytest.mark.django_db
def test_quantity_buttons(client):
    page(client)
    response = change(client, action="update", sku=SOFA, quantity="1", step="1")
    assert response.status_code == 302 and response["Location"] == "/cart/"
    assert session_cart.quantity_of(client.session, SOFA) == 2
    change(client, action="update", sku=SOFA, quantity="7", step="0")
    assert session_cart.quantity_of(client.session, SOFA) == 7
    change(client, action="update", sku=SOFA, quantity="10", step="1")
    assert session_cart.quantity_of(client.session, SOFA) == 10
    change(client, action="update", sku=SOFA, quantity="1", step="-1")
    assert session_cart.quantity_of(client.session, SOFA) == 1


@pytest.mark.django_db
def test_remove_then_undo(client):
    page(client)
    change(client, action="remove", sku="WOD-0032-4")
    html = page(client)
    assert skus(html) == [ALMIRAH_183, SOFA, "WOD-0030-STD"]
    assert '<p role="status">Teak wood dining chairs removed.</p>' in html
    assert '<input type="hidden" name="position" value="1">' in html
    # The notice sits where the line was.
    assert html.index("dining chairs removed") < html.index(f'data-cart-line="{SOFA}"')
    change(client, action="restore", sku="WOD-0032-4", quantity="1", position="1")
    html = page(client)
    assert skus(html) == [ALMIRAH_183, "WOD-0032-4", SOFA, "WOD-0030-STD"]
    assert "removed." not in html


@pytest.mark.django_db
def test_changes_answer_json_to_the_script(client):
    page(client)
    response = client.post(
        "/cart/", {"action": "update", "sku": SOFA, "quantity": "3", "step": "0"}, **JSON
    )
    assert response.json() == {"ok": True, "message": "", "count": 7}
    response = client.post("/cart/", {"action": "remove", "sku": SOFA}, **JSON)
    assert response.json()["count"] == 4
    # The script shows its own Undo, so no notice waits for the next page.
    assert "cart_removed" not in client.session
    response = client.post("/cart/", {"action": "clear"}, **JSON)
    assert response.json() == {"ok": True, "message": "", "count": 0}


@pytest.mark.django_db
def test_clear_cart_shows_only_in_sample_mode_with_lines(client):
    html = page(client)
    assert '<button class="cart-link" type="submit">Clear cart</button>' in html
    assert "Clear cart" not in page(client, "/cart/?state=empty")


# ---------- Add to cart ----------


@pytest.mark.django_db
def test_adding(client):
    response = add(client, ALMIRAH_183, 2, **JSON)
    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "message": "Two door steel almirah with locker, 183 cm added to your cart.",
        "count": 2,
    }
    assert session_cart.quantity_of(client.session, ALMIRAH_183) == 2


@pytest.mark.django_db
def test_adding_again_adds_to_the_quantity(client):
    add(client, SOFA, 2)
    add(client, SOFA, 3)
    assert session_cart.quantity_of(client.session, SOFA) == 5
    assert header_count(page(client, "/")) == 5


@pytest.mark.django_db
def test_the_limit_is_10(client):
    add(client, SOFA, 8)
    response = add(client, SOFA, 5, **JSON)
    assert response.status_code == 200
    assert response.json()["message"] == ("Your cart now has 10 of this, the most for one item.")
    assert session_cart.quantity_of(client.session, SOFA) == 10
    response = add(client, SOFA, 1, **JSON)
    assert response.status_code == 400
    assert "You already have 10 of this in your cart" in response.json()["message"]
    for bad in ("0", "11", "-1", "two", ""):
        assert add(client, ALMIRAH_183, bad, **JSON).status_code == 400
    assert session_cart.quantity_of(client.session, ALMIRAH_183) == 0


@pytest.mark.django_db
@pytest.mark.parametrize(
    "sku, message",
    [
        (ALMIRAH_198, "Sorry, Two door steel almirah with locker, 198 cm is out of stock"),
        (LAMP, "Sorry, Brass floor lamp with fabric shade is out of stock"),
        ("STL-9999-STD", "We could not find that product."),
        ("SOF-0017-183", "We could not find that product."),  # number of a steel product
        ("STL-0017-999", "We could not find that product."),
        ("nonsense", "We could not find that product."),
    ],
)
def test_refused_skus(client, sku, message):
    response = add(client, sku, **JSON)
    assert response.status_code == 400
    assert response.json()["message"].startswith(message)
    assert response.json()["count"] == 0


@pytest.mark.django_db
def test_without_javascript_add_goes_to_the_cart(client):
    response = add(client, SOFA, 1, follow=True)
    assert response.redirect_chain == [("/cart/", 302)]
    html = response.content.decode()
    assert "Three seater fabric sofa, cream added to your cart." in html
    assert skus(html) == [SOFA]


@pytest.mark.django_db
def test_without_javascript_a_refusal_goes_back_with_the_reason(client):
    response = add(client, ALMIRAH_198, 1, follow=True)
    assert response.redirect_chain == [("/product/two-door-steel-almirah-with-locker/", 302)]
    html = response.content.decode()
    assert 'class="message message--error" role="alert"' in html
    assert "198 cm is out of stock, so it was not added." in html


@pytest.mark.django_db
def test_add_needs_csrf():
    from django.test import Client

    strict = Client(enforce_csrf_checks=True)
    assert add(strict, SOFA).status_code == 403


# ---------- The header count ----------


@pytest.mark.django_db
def test_header_count_comes_from_the_session(client):
    assert header_count(page(client, "/")) == 0
    add(client, SOFA, 3)
    add(client, ALMIRAH_183, 1)
    for path in ("/", "/shop/", "/product/three-seater-fabric-sofa-cream/"):
        html = page(client, path)
        assert header_count(html) == 4
        assert '<span class="count-badge">4</span>' in html
        assert "<span data-cart-text>Cart (4 items)</span>" in html


@pytest.mark.django_db
def test_cart_shows_what_was_added(client):
    add(client, SOFA, 1)
    add(client, "WOD-0032-2", 3)
    html = page(client)
    assert skus(html) == [SOFA, "WOD-0032-2"]
    assert '<p class="cart-line__variant">Set of two</p>' in html
    assert "(4 items)" in html


# ---------- The phone bar ----------


@pytest.mark.django_db
def test_phone_bar_markup(client):
    html = page(client)
    lines = session_cart.sample_lines()
    total = calculate_gst([session_cart.tax_line(line) for line in lines], state()).total
    bar = html[
        html.index('<div class="cart-bar"') : html.index(
            "</div>", html.index('<div class="cart-bar"')
        )
    ]
    assert '<div class="cart-bar" hidden data-cart-bar>' in bar
    assert (
        f'<span class="cart-bar__label">Total</span> <span data-cart-bar-total>{inr(total)}</span>'
        in bar
    )
    assert '<a class="btn btn--dark cart-bar__checkout" href="/checkout/">Checkout</a>' in bar


def test_phone_bar_rules():
    rules = re.sub(r"\s+", " ", css())
    assert ".cart-bar { position: fixed;" in rules
    assert ".cart-bar[hidden] { display: none; }" in rules
    assert ".cart-bar:not(.cart-bar--static) { display: none !important; }" in rules
    code = js()
    assert "buttonGone = !entry.isIntersecting && entry.boundingClientRect.bottom < 0;" in code
    assert "}).observe(checkout);" in code and "footerShown =" in code


def test_layout_rules():
    rules = re.sub(r"\s+", " ", css())
    assert "grid-template-columns: minmax(0, 1fr) minmax(20rem, 24rem);" in rules
    assert (
        ".cart-summary { position: sticky; "
        "top: calc(var(--header-fixed-height) + var(--space-5)); }" in rules
    )
    assert ".js .cart-qty__update { display: none; }" in rules


# ---------- No invented claims ----------


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/cart/", "/cart/?state=empty"])
def test_no_invented_claims(client, path):
    text = re.sub(r"<[^>]+>", " ", main(page(client, path))).lower()
    for claim in (
        "free delivery",
        "free shipping",
        "delivered by",
        "delivery by",
        "arrives",
        "in stock",
        "only ",
        "left in stock",
        "emi",
        "rating",
        "hurry",
        "days",
    ):
        assert claim not in text, claim


# ---------- /ui/ ----------


@pytest.mark.django_db
def test_ui_preview_has_the_cart(client, settings):
    settings.DEBUG = True
    html = page(client, "/ui/")
    assert '<h2 id="ui-cart">Cart</h2>' in html
    assert 'class="cart-bar cart-bar--static"' in html
    assert "Teak wood dining chairs removed." in html
    assert "css/cart.css" in html
