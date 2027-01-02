"""The cart page (/cart/), its sample coupons and Add to cart, on the S1 session cart
(docs/DESIGN.md §8.7; the coupon allocation rule in docs/DATA_MODEL.md)."""

import importlib.util
import itertools
import random
import re
from collections import Counter
from decimal import Decimal
from pathlib import Path

import pytest
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.test import Client, override_settings
from django.urls import reverse

from cart import coupons, session_cart, views
from cart.sample import SAMPLE_CART, SAMPLE_COUPONS
from catalog import database, sample
from catalog.sample import sample_tax
from catalog.tests.factory import copy_samples
from core.tax import calculate_gst
from core.templatetags.money import inr

BASE_DIR = Path(settings.BASE_DIR)
STATIC = BASE_DIR / "static"
ALMIRAH_183 = "STL-0017-183"
ALMIRAH_198 = "STL-0017-198"  # out of stock
LAMP = "ACC-0041-STD"  # the brass floor lamp: out of stock
SOFA = "SOF-0049-STD"
CHAIRS_2 = "WOD-0032-2"  # ₹12,999
JSON = {"HTTP_ACCEPT": "application/json"}


@pytest.fixture(params=["sample", "database"])
def client(request, client, settings, monkeypatch):
    """Every page test here runs twice: on the samples, and on the same products as rows in the
    database, with the sample discounts as their prior prices, and the
    sample cart."""
    if request.param == "database":
        request.getfixturevalue("db")
        settings.CATALOGUE_SOURCE = "database"
        prior = copy_samples(stock=50)
        monkeypatch.setattr(database, "prior_prices", lambda: prior)
        # Only a visitor to the samples starts with the sample cart. These tests begin with it.
        monkeypatch.setattr(session_cart, "starts_filled", session_cart.enabled)
    return client


# For what only the samples have: their own picture files and MRPs, and being switched off.
samples_only = pytest.mark.parametrize("client", ["sample"], indirect=True)


def css():
    return (STATIC / "css" / "cart.css").read_text(encoding="utf-8")


def rules():
    return re.sub(r"\s+", " ", re.sub(r"/\*.*?\*/", "", css(), flags=re.S))


def js():
    return (STATIC / "js" / "cart.js").read_text(encoding="utf-8")


def page(client, path="/cart/"):
    response = client.get(path)
    assert response.status_code == 200
    return response.content.decode()


def main(html):
    return html[html.index('<main id="main"') : html.index("</main>")]


def between(html, start, end):
    at = html.index(start)
    return html[at : html.index(end, at)]


def skus(html):
    return re.findall(r'data-cart-line="([^"]+)"', html)


def header_count(html):
    return int(re.search(r'class="site-header__cart".*?, (\d+) items?</span>', html, re.S)[1])


def add(client, sku, quantity=1, **extra):
    return client.post("/cart/add/", {"variant": sku, "quantity": str(quantity)}, **extra)


def change(client, json=False, **data):
    return client.post("/cart/", data, **(JSON if json else {}))


def state():
    return settings.SELLER_STATE_CODE


def text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


# ---------- URLs ----------


def test_urls():
    assert reverse("cart:cart") == "/cart/"
    assert reverse("cart:add") == "/cart/add/"
    assert reverse("orders:checkout") == "/checkout/"


@pytest.mark.django_db
def test_cart_page_is_noindex_with_its_own_template(client):
    response = client.get("/cart/")
    assert response.status_code == 200
    assert "cart/cart.html" in [t.name for t in response.templates]
    html = response.content.decode()
    assert '<meta name="robots" content="noindex">' in html
    assert "<title>Cart | " in html
    for name in ("css/rail.css", "css/cart.css", "js/rail.js", "js/cart.js"):
        assert name in html
    assert html.index("js/rail.js") < html.index("js/cart.js")
    assert "no-cache" in response["Cache-Control"]  # session data: never cached


@pytest.mark.django_db
def test_checkout_with_an_empty_cart_goes_to_the_cart(client):
    # Checkout itself: core/tests/test_checkout.py.
    response = client.get("/checkout/")
    assert response.status_code == 302 and response["Location"] == "/cart/"


@pytest.mark.django_db
def test_add_needs_post(client):
    assert client.get("/cart/add/").status_code == 405


@pytest.mark.django_db
def test_header_and_view_cart_go_to_the_cart(client):
    html = page(client, "/product/two-door-steel-almirah-with-locker/")
    assert '<a class="site-header__cart" href="/cart/">' in html
    assert '<a class="btn btn--dark" href="/cart/">View cart</a>' in html


# ---------- Layout ----------


@pytest.mark.django_db
def test_layout_markup(client):
    html = main(page(client))
    assert '<div class="cart-page">' in html
    layout = html[html.index('<div class="cart-layout') :]
    assert layout.startswith('<div class="cart-layout" data-cart>')
    assert (
        '<section class="cart-panel cart-items" aria-labelledby="cart-title">'
        '\n        <h1 class="cart-items__title" id="cart-title">Your cart '
        '<span class="cart-items__count" data-cart-count>(5 items)</span></h1>' in html
    )
    # Items, then the summary and the help panel beside it, then the picks under both.
    assert (
        html.index('class="cart-panel cart-items"')
        < html.index('<div class="cart-side" data-cart-side>')
        < html.index('<aside class="cart-panel cart-summary"')
        < html.index('<nav class="cart-panel cart-help"')
        < html.index('<section class="container section related picks"')
    )


@pytest.mark.django_db
def test_help_panel(client):
    help_panel = between(page(client), '<nav class="cart-panel cart-help"', "</nav>")
    assert 'aria-label="Before you order"' in help_panel
    assert '<a class="cart-help__link" href="/refund-policy/">Returns policy' in help_panel
    assert '<a class="cart-help__link" href="/terms/">Terms and conditions' in help_panel
    assert '<a class="cart-help__link" href="/track/">Track your order' in help_panel
    assert help_panel.count("<svg") == 3  # a chevron each


def test_layout_rules():
    r = rules()
    assert ".cart-body main { background: var(--color-panel); }" in r
    assert (
        ".cart-panel { padding: var(--space-4); border: 1px solid var(--color-line); "
        "background: var(--color-white); }" in r
    )
    assert "grid-template-columns: minmax(0, 62fr) minmax(0, 38fr); gap: 1.5rem;" in r
    assert (
        ".cart-side { position: sticky; top: calc(var(--header-fixed-height) + var(--space-5)); }"
        in r
    )
    assert ".cart-layout.is-empty { grid-template-columns: minmax(0, 1fr); }" in r
    # Phones: the panels reach the screen edges, 16 px inside.
    assert (
        "@media (max-width: 56.25em) { .cart-layout { margin-inline: "
        "calc(-1 * var(--page-gutter)); } }" in r
    )
    assert "@media (min-width: 56.3125em) { .cart-items__title { font-size: 2rem; } }" in r
    assert "border-radius: 0;" in r and "border-radius: 50%" in r  # only the round arrow
    assert r.count("border-radius:") == 3  # two text boxes square, the arrow round


def test_line_rules():
    r = rules()
    # 88 px picture on phones, 120 px from 901 px.
    assert "grid-template-columns: 5.5rem minmax(0, 1fr);" in r
    assert 'grid-template-areas: "media info" "media money" "actions actions";' in r
    assert "grid-template-columns: 7.5rem minmax(0, 1fr) auto;" in r
    assert 'grid-template-areas: "media info money" "media actions actions";' in r
    assert "font-size: 1rem; font-weight: 700;" in r  # the name, 16 px bold
    assert ".cart-line__variant { color: var(--color-muted); font-size: var(--text-sm); }" in r
    assert "font-size: var(--text-xs);" in r.split(".cart-line__sku {")[1].split("}")[0]


# ---------- The sample cart and the empty cart ----------


@pytest.mark.django_db
def test_first_open_shows_the_sample_cart(client):
    html = page(client)
    lines = session_cart.sample_lines()
    assert len(lines) == 4 == len(SAMPLE_CART)
    assert skus(html) == [ALMIRAH_183, "WOD-0032-4", SOFA, "WOD-0030-STD"]
    assert [line.quantity for line in lines] == [1, 1, 1, 2]
    assert header_count(html) == 5


@pytest.mark.django_db
def test_sample_cart_is_used_only_the_first_time(client):
    page(client)
    assert change(client, action="clear").status_code == 302
    html = page(client)
    assert skus(html) == [] and header_count(html) == 0
    assert '<div class="cart-empty" data-cart-empty>' in html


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
    assert "cart-summary" not in main(html) and "data-cart-bar" not in html
    assert '<div class="cart-layout is-empty" data-cart>' in html
    assert len(skus(page(client))) == 4


@samples_only
@pytest.mark.django_db
def test_empty_cart(client):
    html = main(page(client, "/cart/?state=empty"))
    empty = between(html, '<div class="cart-empty"', "</a>")
    assert '<p class="cart-empty__title">Your cart is empty</p>' in empty
    assert '<a class="btn btn--dark cart-empty__browse" href="/shop/">Browse products' in empty
    assert "(0 items)" not in html
    # Then "Picked for your cart" with the featured products that can be bought.
    picks = between(html, '<section class="container section related picks"', "</section>")
    assert picks.count('<article class="product-card">') == 7  # 8 featured, the lamp is out
    assert "brass-floor-lamp" not in picks


@samples_only
@pytest.mark.django_db
@override_settings(SHOW_SAMPLE_CONTENT=False)
def test_without_sample_content_the_cart_stays_empty(client):
    html = page(client)
    assert skus(html) == [] and header_count(html) == 0
    assert "data-cart-coupon-box" not in html and "Apply coupon code" not in html
    response = add(client, SOFA, **JSON)
    assert response.status_code == 400
    assert response.json()["message"] == (
        "The cart is not open yet. Please ask us about this product."
    )
    assert change(client, json=True, action="coupon", code="SAMPLE10").status_code == 400
    assert coupons.find("SAMPLE10") is None
    assert header_count(page(client, "/")) == 0


@override_settings(SHOW_SAMPLE_CONTENT=False)
def test_sample_tax_codes_never_run_without_sample_content():
    with pytest.raises(ImproperlyConfigured):
        sample_tax(sample.get_product("three-seater-fabric-sofa-cream"))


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
    code = (BASE_DIR / "catalog" / "sample.py").read_text(encoding="utf-8")
    assert "SAMPLE PLACEHOLDERS, NOT TAX ADVICE" in code and "PRD D8" in code
    design = (BASE_DIR / "docs" / "DESIGN.md").read_text(encoding="utf-8")
    assert "**The HSN codes and GST rates are sample placeholders**" in design


# ---------- Money without a coupon ----------


def test_numbers_come_from_calculate_gst():
    lines = session_cart.sample_lines()
    numbers = views.summary(lines)
    result = calculate_gst([session_cart.tax_line(line) for line in lines], state())
    assert numbers["subtotal"] == numbers["total"] == result.total == Decimal("324995")
    assert numbers["gst_total"] == result.tax_total
    assert numbers["discount"] == 0 and numbers["coupon"] == "" and numbers["item_count"] == 5
    for view, line, gst_line in zip(views.line_views(lines), lines, result.lines, strict=True):
        assert view["line_total"] == gst_line.line_total == line.variant.price * line.quantity


def test_each_line_carries_calculate_gst_for_quantities_1_to_10():
    lines = session_cart.sample_lines()
    for line, view in zip(lines, views.line_views(lines), strict=True):
        totals = [int(n) for n in view["totals"].split(",")]
        gst = [int(n) for n in view["gst"].split(",")]
        assert len(totals) == len(gst) == 10
        for quantity in range(1, 11):
            one = calculate_gst([session_cart.tax_line(line, quantity)], state()).lines[0]
            assert totals[quantity - 1] == int(one.line_total * 100)
            assert gst[quantity - 1] == int((one.cgst + one.sgst + one.igst) * 100)


def test_adding_the_lines_equals_calculate_gst_for_every_quantity():
    """What cart.js does without a coupon (pick each line's numbers and add them) always
    equals calculate_gst over the whole cart, for every mix of quantities in the sample cart."""
    lines = session_cart.sample_lines()
    line_data = views.line_views(lines)
    totals = [[int(n) for n in v["totals"].split(",")] for v in line_data]
    gst = [[int(n) for n in v["gst"].split(",")] for v in line_data]
    for quantities in itertools.product(range(1, 11), repeat=len(lines)):
        result = calculate_gst(
            [session_cart.tax_line(line, q) for line, q in zip(lines, quantities, strict=True)],
            state(),
        )
        picked = [q - 1 for q in quantities]
        assert sum(t[i] for t, i in zip(totals, picked, strict=True)) == int(result.total * 100)
        assert sum(g[i] for g, i in zip(gst, picked, strict=True)) == int(result.tax_total * 100)


def test_cart_script_does_no_money_maths():
    code = re.sub(r"/\*.*?\*/", "", js(), flags=re.S)
    code = re.sub(r"//[^\n]*", "", code)
    assert "*" not in code  # no multiplying
    lowered = code.lower().replace("data-cart-gst", "")
    for word in ("rate", "hsn", "percent", "118", "1.18", "discount ="):
        assert word not in lowered, word
    assert 'numbers(line, "data-cart-totals")[quantity - 1]' in code
    assert 'numbers(line, "data-cart-gst")[quantity - 1]' in code
    # With a coupon the summary waits for the server.
    assert 'if (totalsBox) totalsBox.classList.add("is-busy");' in code
    assert "totalsBox.innerHTML = summary.totals;" in code


# ---------- The summary panel ----------


@pytest.mark.django_db
def test_summary_rows(client):
    html = main(page(client))
    lines = session_cart.sample_lines()
    result = calculate_gst([session_cart.tax_line(line) for line in lines], state())
    summary = between(html, '<aside class="cart-panel cart-summary"', "</aside>")
    assert '<h2 class="cart-summary__title" id="summary-title">Order summary</h2>' in summary
    assert (
        "<dt>Products <span data-cart-items>(5)</span></dt>"
        f"<dd data-cart-subtotal>{inr(result.total)}</dd>" in summary
    )
    assert "Coupon (" not in summary  # only when one is applied
    assert (
        '<p class="cart-totals__delivery" data-cart-delivery>Delivery, added at checkout: '
        '<strong>₹1,500</strong> <span class="cart-sample">Sample</span></p>' in summary
    )
    assert (
        '<div class="cart-totals__row cart-totals__grand"><dt>Total before delivery</dt>'
        f"<dd data-cart-total>{inr(result.total)}</dd></div>" in summary
    )
    assert f"Includes GST of <span data-cart-gst-total>{inr(result.tax_total)}</span>" in summary
    assert '<summary class="coupon__toggle">Apply coupon code' in summary
    assert (
        '<a class="cart-summary__checkout" href="/checkout/" data-cart-checkout>'
        "<span>Continue to checkout</span>"
        '<span class="cart-summary__arrow" aria-hidden="true">' in summary
    )
    assert '<a class="cart-summary__continue" href="/shop/">Continue shopping</a>' in summary
    # Order: numbers, coupon row, checkout.
    assert (
        summary.index("Total before delivery")
        < summary.index("Apply coupon code")
        < summary.index("Continue to checkout")
    )


def test_summary_rules():
    r = rules()
    assert (
        ".cart-summary__title { margin: 0 0 var(--space-4); font-size: 1rem; font-weight: 700; }"
        in r
    )
    assert "border-top: 2px solid var(--color-ink);" in r
    assert ".cart-totals__grand dd { font-size: 1.75rem; font-weight: 700;" in r  # 28 px
    assert ".cart-totals__discount dd { color: var(--color-success);" in r
    checkout = r.split(".cart-summary__checkout {")[1].split("}")[0]
    assert "min-height: 4rem;" in checkout and "background: var(--color-navy);" in checkout
    assert "justify-content: space-between;" in checkout
    arrow = r.split(".cart-summary__arrow {")[1].split("}")[0]
    assert "border-radius: 50%;" in arrow and "background: var(--color-white);" in arrow


# ---------- A line ----------


@samples_only
@pytest.mark.django_db
def test_line_markup(client):
    html = main(page(client))
    lines = re.findall(r'<li class="cart-line" data-cart-line=.*?</li>', html, re.S)
    assert len(lines) == 4
    almirah, chairs, sofa, dining = lines
    link = "/product/two-door-steel-almirah-with-locker/?variant=STL-0017-183"
    assert f'<a class="cart-line__picture" href="{link}" tabindex="-1" aria-hidden="true">' in (
        almirah
    )
    assert (
        '<p class="cart-line__sku"><span class="visually-hidden">Item number </span>'
        "STL-0017-183</p>" in almirah
    )
    assert f'<h2 class="cart-line__name"><a href="{link}" data-cart-link>' in almirah
    assert '<p class="cart-line__variant">183 cm · Steel</p>' in almirah
    assert '<p class="cart-line__variant">Set of four · ' in chairs
    # No ?variant and no size for a product without options: the material only.
    assert '<a href="/product/three-seater-fabric-sofa-cream/" data-cart-link>' in sofa
    assert '<p class="cart-line__variant">Fabric</p>' in sofa
    assert '<p class="cart-line__tag">Made to order</p>' in dining
    assert all("Made to order" not in line for line in (almirah, chairs, sofa))
    # The line price; the unit price, MRP and % off only with a saving or quantity above 1.
    assert "<span data-cart-line-total>₹16,999</span>" in almirah
    assert '<div class="cart-line__unit" data-cart-unit>' in almirah  # a saving
    assert '<s class="price__mrp"><span class="visually-hidden">MRP </span>₹19,499</s>' in almirah
    assert '<span class="price__off">12% off</span>' in almirah
    assert "data-cart-saving" in almirah and "data-cart-saving" not in sofa
    assert '<div class="cart-line__unit" hidden data-cart-unit>' in sofa  # 1, no saving
    assert '<div class="cart-line__unit" data-cart-unit>' in dining  # quantity 2
    assert "<span data-cart-line-total>₹2,49,998</span>" in dining
    # Remove, then the stepper (a typed 0 removes the line).
    assert almirah.index('class="cart-line__remove"') < almirah.index('class="cart-qty"')
    assert 'min="0" max="10" step="1" value="1" data-cart-qty-input' in almirah
    assert "(0 removes it)</label>" in almirah
    assert 'value="-1" aria-controls="qty-STL-0017-183" data-cart-step="-1" disabled' in almirah
    assert 'Remove<span class="visually-hidden"> Two door steel almirah with locker</span>' in (
        almirah
    )
    assert 'name="csrfmiddlewaretoken"' in almirah


@pytest.mark.django_db
def test_ids_are_unique(client):
    ids = re.findall(r'\bid="([^"]+)"', page(client))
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
def test_a_typed_zero_removes_the_line_with_undo(client):
    page(client)
    change(client, action="update", sku=SOFA, quantity="0", step="0")
    html = page(client)
    assert SOFA not in skus(html)
    assert '<p role="status">Three seater fabric sofa, cream removed.</p>' in html
    assert '<input type="hidden" name="quantity" value="1">' in html


@pytest.mark.django_db
def test_remove_then_undo(client):
    page(client)
    change(client, action="remove", sku="WOD-0032-4")
    html = page(client)
    assert skus(html) == [ALMIRAH_183, SOFA, "WOD-0030-STD"]
    assert '<p role="status">Teak wood dining chairs removed.</p>' in html
    assert '<input type="hidden" name="position" value="1">' in html
    assert html.index("dining chairs removed") < html.index(f'data-cart-line="{SOFA}"')
    change(client, action="restore", sku="WOD-0032-4", quantity="1", position="1")
    html = page(client)
    assert skus(html) == [ALMIRAH_183, "WOD-0032-4", SOFA, "WOD-0030-STD"]
    assert "removed." not in html


@pytest.mark.django_db
def test_clear_cart_shows_only_in_sample_mode_with_lines(client):
    assert '<button class="cart-link" type="submit">Clear cart</button>' in page(client)
    assert "Clear cart" not in page(client, "/cart/?state=empty")


# ---------- The summary POST ----------


@pytest.mark.django_db
def test_changes_answer_with_the_new_summary(client):
    page(client)
    response = change(client, json=True, action="update", sku=SOFA, quantity="3", step="0")
    answer = response.json()
    assert answer["ok"] is True and answer["count"] == 7
    summary = answer["summary"]
    lines = session_cart.lines(client.session)
    numbers = views.summary(lines)
    assert summary["total"] == inr(numbers["total"])
    assert f"<dd data-cart-subtotal>{inr(numbers['subtotal'])}</dd>" in summary["totals"]
    assert "<dt>Products <span data-cart-items>(7)</span></dt>" in summary["totals"]
    assert f"<span data-cart-gst-total>{inr(numbers['gst_total'])}</span>" in summary["totals"]
    assert '<details class="coupon"' in summary["coupon"]
    assert summary["has_coupon"] is False and summary["dropped"] == ""
    # The script shows its own Undo, so no notice waits for the next page.
    change(client, json=True, action="remove", sku=SOFA)
    assert "cart_removed" not in client.session
    answer = change(client, json=True, action="clear").json()
    assert answer["ok"] is True and answer["count"] == 0


# ---------- Coupons ----------


def lines_of(*pairs):
    """Session-free lines: (sku, quantity) pairs."""
    result = []
    for sku, quantity in pairs:
        page_, variant = session_cart.find(sku)
        result.append(session_cart.Line(page_, variant, quantity))
    return result


def test_sample_codes():
    assert SAMPLE_COUPONS == {
        "SAMPLE10": {"percent": 10, "amount": 0, "minimum": 20000},
        "SAMPLE500": {"percent": 0, "amount": 500, "minimum": 0},
    }
    assert coupons.find(" sample10 ") is SAMPLE_COUPONS["SAMPLE10"]
    assert coupons.find("SAMPLE20") is None


def test_sample10_on_the_sample_cart():
    lines = session_cart.sample_lines()
    numbers = views.summary(lines, "SAMPLE10")
    # 10% of ₹3,24,995 is ₹32,499.50, rounded DOWN to whole rupees.
    assert numbers["discount"] == Decimal("32499")
    assert numbers["subtotal"] == Decimal("324995")
    assert numbers["total"] == Decimal("292496")
    assert numbers["coupon"] == "SAMPLE10"
    assert sum(numbers["shares"]) == 3249900


def test_sample500_has_no_minimum():
    numbers = views.summary(lines_of((CHAIRS_2, 1)), "sample500")
    assert numbers["coupon"] == "SAMPLE500"
    assert numbers["discount"] == Decimal("500")
    assert numbers["total"] == Decimal("12499")


def test_sample10_needs_its_minimum():
    numbers = views.summary(lines_of((CHAIRS_2, 1)), "SAMPLE10")  # ₹12,999
    assert numbers["coupon"] == "" and numbers["discount"] == 0
    assert numbers["refused"].message == "SAMPLE10 needs an order of ₹20,000 or more."
    numbers = views.summary(lines_of((CHAIRS_2, 2)), "SAMPLE10")  # ₹25,998
    assert numbers["discount"] == Decimal("2599")  # ₹2,599.80 rounded down


@pytest.mark.parametrize("subtotal", [0, 1, 99, 499, 500, 1999, 20000, 324995, 1000000])
def test_discounts_are_whole_rupees_and_never_above_the_subtotal(subtotal):
    for coupon in SAMPLE_COUPONS.values():
        found = coupons.discount(coupon, Decimal(subtotal))
        assert found == found.to_integral_value() and 0 <= found <= subtotal


@pytest.mark.django_db
def test_applying_codes(client):
    page(client)
    answer = change(client, json=True, action="coupon", code=" sample10 ").json()
    assert answer["ok"] is True
    assert answer["message"] == "SAMPLE10 applied. You save ₹32,499."
    summary = answer["summary"]
    assert summary["has_coupon"] is True and summary["total"] == "₹2,92,496"
    assert (
        '<div class="cart-totals__row cart-totals__discount">'
        '<dt>Coupon (<span class="code">SAMPLE10</span>)</dt>'
        "<dd data-cart-discount>−₹32,499</dd></div>" in summary["totals"]
    )
    assert '<details class="coupon" open data-coupon>' in summary["coupon"]
    assert "SAMPLE10</span>" in summary["coupon"]  # the chip
    assert "SAMPLE10 applied. You save ₹32,499." in summary["coupon"]
    assert session_cart.coupon(client.session) == "SAMPLE10"


@pytest.mark.django_db
def test_one_coupon_at_a_time(client):
    page(client)
    change(client, json=True, action="coupon", code="SAMPLE10")
    answer = change(client, json=True, action="coupon", code="SAMPLE500").json()
    assert answer["message"] == "SAMPLE500 replaced SAMPLE10. You save ₹500."
    assert session_cart.coupon(client.session) == "SAMPLE500"
    assert 'Coupon (<span class="code">SAMPLE10</span>)' not in answer["summary"]["totals"]
    assert 'Coupon (<span class="code">SAMPLE500</span>)' in answer["summary"]["totals"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "code, message",
    [
        ("NOPE", "This code isn't valid."),
        ("SAMPLE 10", "This code isn't valid."),
        ("", "Enter a coupon code."),
        ("   ", "Enter a coupon code."),
    ],
)
def test_refused_codes(client, code, message):
    page(client)
    response = change(client, json=True, action="coupon", code=code)
    assert response.status_code == 400
    assert response.json()["message"] == message
    coupon = response.json()["summary"]["coupon"]
    assert f'role="alert">{message}</p>'.replace("'", "&#x27;") in coupon
    assert 'aria-invalid="true" aria-describedby="coupon-message"' in coupon
    assert session_cart.coupon(client.session) == ""


@pytest.mark.django_db
def test_minimum_is_refused_with_the_reason(client):
    add(client, CHAIRS_2, 1)
    page(client)
    answer = change(client, json=True, action="coupon", code="SAMPLE10").json()
    assert answer["ok"] is False
    assert answer["message"] == "SAMPLE10 needs an order of ₹20,000 or more."


@pytest.mark.django_db
def test_coupon_is_checked_again_after_a_change(client):
    add(client, CHAIRS_2, 2)  # ₹25,998
    page(client)
    assert change(client, json=True, action="coupon", code="SAMPLE10").json()["ok"] is True
    answer = change(client, json=True, action="update", sku=CHAIRS_2, quantity="1").json()
    dropped = "SAMPLE10 was removed: it needs an order of ₹20,000 or more."
    assert answer["summary"]["dropped"] == dropped
    assert answer["summary"]["has_coupon"] is False
    assert "Coupon (" not in answer["summary"]["totals"]
    assert dropped in answer["summary"]["coupon"]
    assert session_cart.coupon(client.session) == ""


@pytest.mark.django_db
def test_coupons_without_javascript(client):
    page(client)
    response = change(client, action="coupon", code="SAMPLE10")
    assert response.status_code == 302
    html = page(client)
    assert 'Coupon (<span class="code">SAMPLE10</span>)' in html and "−₹32,499" in html
    assert "SAMPLE10 applied. You save ₹32,499." in html
    assert '<details class="coupon" open data-coupon>' in html
    change(client, action="coupon", code="BAD")
    html = page(client)
    assert 'role="alert">This code isn&#x27;t valid.</p>' in html
    # A refused code leaves the applied one.
    assert 'Coupon (<span class="code">SAMPLE10</span>)' in html
    change(client, action="coupon_remove")
    html = page(client)
    assert "Coupon (" not in html and "SAMPLE10 removed." in html
    # A cart below the minimum after a reload loses the coupon with the reason.
    change(client, action="coupon", code="SAMPLE10")
    change(client, action="clear")
    assert session_cart.coupon(client.session) == ""


@pytest.mark.django_db
def test_coupon_markup(client):
    page(client)
    coupon = between(page(client), '<details class="coupon"', "</details>")
    assert '<summary class="coupon__toggle">Apply coupon code' in coupon
    assert '<span class="coupon__sign" aria-hidden="true"></span>' in coupon
    assert '<label class="visually-hidden" for="coupon-code">Coupon code</label>' in coupon
    assert '<input type="hidden" name="action" value="coupon">' in coupon
    assert '<button class="btn btn--dark coupon__apply" type="submit">Apply</button>' in coupon
    assert '<details class="coupon" data-coupon>' in page(client)  # closed until used


@pytest.mark.django_db
def test_pages_preview_shows_a_note_instead_of_the_coupon_form(client):
    spec = importlib.util.spec_from_file_location(
        "build_pages", BASE_DIR / "scripts" / "build_pages.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    html = module.finish(page(client), "/QNC-ECOM-WEB/", "/cart/")
    assert '<details class="coupon"' not in html
    assert '<p class="coupon__note">Coupons work on the full site.</p>' in html


# ---------- The allocation rule ----------


def test_allocation_examples():
    assert coupons.allocate(0, [100, 200]) == [0, 0]
    assert coupons.allocate(300, [100, 200]) == [100, 200]  # the whole bill
    # 100 split 1:1:1 is 33 each, the leftover paisa to the largest (the first of equals).
    assert coupons.allocate(100, [500, 500, 500]) == [34, 33, 33]
    assert coupons.allocate(10, [1, 1000]) == [0, 10]
    with pytest.raises(ValueError):
        coupons.allocate(301, [100, 200])
    with pytest.raises(ValueError):
        coupons.allocate(-1, [100])


def test_allocation_never_goes_below_zero():
    shares = coupons.allocate(1000, [1000, 0])
    assert shares == [1000, 0]
    # The largest line has no room left: the leftover goes to the next one.
    assert coupons.allocate(5, [3, 2]) == [3, 2]
    rng = random.Random(22122026)
    for _ in range(2000):
        lines = [rng.randint(0, 5_000_000) for _ in range(rng.randint(1, 6))]
        discount = rng.randint(0, sum(lines))
        shares = coupons.allocate(discount, lines)
        assert sum(shares) == discount
        assert all(0 <= share <= line for share, line in zip(shares, lines, strict=True))


def test_calculate_gst_gets_the_discounted_lines(monkeypatch):
    calls = []
    real = views.calculate_gst

    def spy(lines, place):
        calls.append(lines)
        return real(lines, place)

    monkeypatch.setattr(views, "calculate_gst", spy)
    lines = session_cart.sample_lines()
    numbers = views.summary(lines, "SAMPLE10")
    discounted = calls[-1]
    totals = [line.variant.price * line.quantity for line in lines]
    assert [d["quantity"] for d in discounted] == [1, 1, 1, 1]
    assert all(d["price_includes_tax"] is True for d in discounted)
    for d, total, share in zip(discounted, totals, numbers["shares"], strict=True):
        assert d["unit_price"] == total - Decimal(share) / 100
    assert sum(d["unit_price"] for d in discounted) == numbers["total"]


@pytest.mark.parametrize("code", ["SAMPLE10", "SAMPLE500"])
def test_every_quantity_mix_with_each_coupon(code):
    """For every mix of quantities in the sample cart: the shares add up to the whole-rupee
    discount to the paisa, no line goes below 0, and the total and GST are calculate_gst's
    over the discounted lines."""
    base = session_cart.sample_lines()
    coupon = SAMPLE_COUPONS[code]
    for quantities in itertools.product(range(1, 11), repeat=len(base)):
        lines = [
            session_cart.Line(line.page, line.variant, q)
            for line, q in zip(base, quantities, strict=True)
        ]
        line_paise = [int(line.variant.price * line.quantity * 100) for line in lines]
        subtotal = Decimal(sum(line_paise)) / 100
        numbers = views.summary(lines, code)
        discount = numbers["discount"]
        assert discount == coupons.discount(coupon, subtotal)
        assert discount == discount.to_integral_value()
        assert sum(numbers["shares"]) == int(discount * 100)
        assert all(
            0 <= share <= paise for share, paise in zip(numbers["shares"], line_paise, strict=True)
        )
        assert numbers["total"] == subtotal - discount


# ---------- Picked for your cart ----------


def rail_cards(html):
    return re.findall(r'<article class="product-card">.*?</article>', html, re.S)


@pytest.mark.django_db
def test_picks_markup(client):
    html = main(page(client))
    picks = between(html, '<section class="container section related picks"', "</section>")
    assert 'aria-labelledby="picks-title" data-rail>' in picks
    assert '<h2 id="picks-title">Picked for your cart</h2>' in picks
    assert '<ul class="rail" id="picks-list" data-rail-list>' in picks
    cards = rail_cards(picks)
    assert 0 < len(cards) <= 12
    assert '<div class="related__buttons" hidden data-rail-buttons>' in picks
    assert 'aria-controls="picks-list"' in picks
    # No full-width button left in the row: only the round icon buttons.
    row = picks[: picks.index('<div class="related__buttons"')]
    assert "btn " not in row and "pick__add" not in row
    assert row.count('class="card-action__button') == len(cards)


@samples_only
@pytest.mark.django_db
def test_icon_button_for_each_kind(client):
    """Both kinds, across the full cart's picks and the empty cart's (featured products)."""
    picks = "".join(
        between(
            main(page(client, path)),
            '<section class="container section related picks"',
            "</section>",
        )
        for path in ("/cart/", "/cart/?state=empty")
    )
    kinds = Counter()
    for card in rail_cards(picks):
        name = re.search(r'class="product-card__link" href="[^"]+">([^<]+)</a>', card)[1]
        body = card[card.index('<div class="product-card__body">') :]
        # Beside the name: the name and detail first, the circle, then the price.
        assert (
            body.index("product-card__name")
            < body.index("card-action")
            < body.index('class="price')
        )
        if "card-action__button--add" in card:
            kinds["add"] += 1
            assert (
                '<form class="card-action" method="post" action="/cart/add/" data-card-add>' in card
            )
            assert '<input type="hidden" name="quantity" value="1">' in card
            assert '<input type="hidden" name="from" value="cart">' in card
            assert 'name="csrfmiddlewaretoken"' in card
            assert (
                '<button class="card-action__button card-action__button--add" type="submit" '
                f'aria-label="Add {name} to cart">' in card
            )
            assert '<span class="card-action__tip" aria-hidden="true">Add to cart</span>' in card
            assert '<path d="M12 11.5v6M9 14.5h6"/>' in card  # the cart-plus icon
        else:
            kinds["choose"] += 1
            url = re.search(r'class="product-card__link" href="([^"]+)"', card)[1]
            assert (
                f'<a class="card-action__button card-action__button--choose" href="{url}" '
                f'aria-label="Choose options for {name}">' in card
            )
            assert '<span class="card-action__tip" aria-hidden="true">Choose options</span>' in card
    assert kinds["add"] and kinds["choose"]


@pytest.mark.django_db
def test_home_and_shop_cards_have_no_icon_button(client):
    for path in ("/", "/shop/"):
        assert "card-action" not in page(client, path)
        assert "product-card__body" not in page(client, path)


def test_icon_button_rules():
    r = re.sub(
        r"\s+",
        " ",
        re.sub(r"/\*.*?\*/", "", (STATIC / "css" / "rail.css").read_text("utf-8"), flags=re.S),
    )
    assert "grid-template-columns: minmax(0, 1fr) var(--tap-size);" in r
    button = r.split(".card-action__button {")[1].split("}")[0]
    for rule in (
        "width: var(--tap-size);",
        "height: var(--tap-size);",
        "border: 1.5px solid var(--color-navy);",
        "border-radius: 50%;",
        "background: var(--color-white);",
    ):
        assert rule in button, rule
    assert ".card-action__button svg { width: 20px; height: 20px; stroke-width: 1.75; }" in r
    assert (
        ".card-action__button--add { background: var(--color-navy); color: var(--color-white); }"
        in r
    )
    assert (
        ".card-action__button--add:hover { border-color: var(--color-deep); "
        "background: var(--color-deep); }" in r
    )
    assert (
        ".card-action__button:focus-visible { outline: var(--focus-width) solid var(--focus-color);"
        in r
    )
    assert "z-index: 1;" in r.split(".card-action {")[1].split("}")[0]  # above the card's link
    tip = r.split(".card-action__tip {")[1].split("}")[0]
    assert "bottom: calc(100% + var(--space-2));" in tip and "right: 0;" in tip
    assert "visibility: hidden;" in tip
    assert (
        ".card-action__button:hover .card-action__tip, "
        ".card-action__button:focus-visible .card-action__tip { opacity: 1; visibility: visible; }"
        in r
    )


def test_rails_at_320_px():
    """Below 400 px 1.5 cards are in view: at 320 px (16 px gutters, a 16 px gap) a card is
    (288 - 16) / 1.5, about 181 px, leaving about 129 px for the name beside the 44 px circle
    and its 8 px gap. Phones cut the name to two lines; the price stays on one line."""
    r = re.sub(
        r"\s+",
        " ",
        re.sub(r"/\*.*?\*/", "", (STATIC / "css" / "rail.css").read_text("utf-8"), flags=re.S),
    )
    assert (
        "@media (max-width: 24.9375em) { .rail { grid-auto-columns: "
        "calc((100% - var(--rail-gap)) / 1.5); } }" in r
    )
    card = (320 - 2 * 16 - 16) / 1.5
    assert card - 44 - 8 > 120
    assert (
        "@media (max-width: 56.25em) { .rail .product-card__name { "
        "-webkit-line-clamp: 2; line-clamp: 2; } }" in r
    )
    assert ".product-card__body > .price { white-space: nowrap; }" in r
    assert ".product-card__body > * { grid-column: 1 / -1; }" in r  # price under both
    # The longest picks price fits one line in the card at 320 px (about 9 px a figure at 17 px).
    longest = max(
        len(inr(c["price"])) for c in views.picks([]) + views.picks(session_cart.sample_lines())
    )
    assert longest * 10 < card


# ---------- After adding from the picks ----------


@pytest.mark.django_db
def test_after_adding_the_message_and_the_lit_line(client):
    page(client)
    client.post("/cart/add/", {"variant": CHAIRS_2, "quantity": "1", "from": "cart"})
    html = main(page(client))
    items = between(html, '<section class="cart-panel cart-items"', "</section>")
    assert '<p class="cart-notice" role="status">' in items[: items.index('<ul class="cart-lines"')]
    assert "<span>Teak wood dining chairs, Set of two added to your cart.</span>" in items
    assert f'<li class="cart-line is-added" data-cart-line="{CHAIRS_2}"' in items
    assert items.count("is-added") == 1
    # Only once: the next visit has neither.
    html = page(client)
    assert "cart-notice" not in html and "is-added" not in html


@pytest.mark.django_db
def test_adding_again_lights_the_increased_line(client):
    page(client)
    client.post("/cart/add/", {"variant": SOFA, "quantity": "1", "from": "cart"})
    html = page(client)
    assert f'<li class="cart-line is-added" data-cart-line="{SOFA}"' in html
    assert session_cart.quantity_of(client.session, SOFA) == 2


@pytest.mark.django_db
def test_a_refused_add_shows_its_reason_in_the_same_place(client):
    page(client)
    client.post("/cart/add/", {"variant": LAMP, "quantity": "1", "from": "cart"})
    items = between(main(page(client)), '<section class="cart-panel cart-items"', "</section>")
    assert '<p class="cart-notice cart-notice--error" role="alert">' in items
    assert (
        "Sorry, Brass floor lamp with fabric shade is out of stock, so it was not added." in items
    )
    assert "is-added" not in items


def test_highlight_rules():
    # It stays until the page changes: messages and forms never animate (DESIGN.md section 13).
    r = rules()
    assert ".cart-line.is-added { background: var(--color-panel); box-shadow:" in r
    assert "cart-added" not in r


def test_picks_same_sub_category_first_and_nothing_in_the_cart():
    lines = lines_of((SOFA, 1))
    cards = views.picks(lines)
    assert 0 < len(cards) <= 12
    sofa = lines[0].page.product
    by_url = {sample.product_url(p.slug): p for p in sample.sample_products()}
    products = [by_url[card["url"]] for card in cards]
    assert sofa.slug not in {p.slug for p in products}
    same = [p.sub == sofa.sub for p in products]
    # Every same-sub-category product comes before any other.
    assert same == sorted(same, reverse=True) and same[0]
    assert all(p.category == sofa.category for p in products)


def test_picks_never_include_what_is_in_the_cart():
    lines = session_cart.sample_lines()
    in_cart = {sample.product_url(line.page.product.slug) for line in lines}
    cards = views.picks(lines)
    assert cards and not in_cart & {card["url"] for card in cards}


def test_picks_add_or_choose_options():
    for card in views.picks(session_cart.sample_lines()) + views.picks([]):
        page_ = sample.product_page(card["url"].strip("/").split("/")[-1])
        assert page_.default.available
        if page_.option_label or len(page_.variants) > 1:
            assert card["choose_url"] == card["url"] and "add_sku" not in card
        else:
            assert card["add_sku"] == page_.default.sku and "choose_url" not in card


@pytest.mark.django_db
def test_picks_hidden_when_nothing_is_related(client, monkeypatch):
    monkeypatch.setattr(views, "picks", lambda lines, limit=12: [])
    html = page(client)
    assert "Picked for your cart" not in html


@pytest.mark.django_db
def test_adding_a_pick_comes_back_to_the_cart(client):  # refused or not
    page(client)
    response = client.post("/cart/add/", {"variant": LAMP, "quantity": "1", "from": "cart"})
    assert response["Location"] == "/cart/"  # a refusal stays on the cart page
    response = client.post("/cart/add/", {"variant": CHAIRS_2, "quantity": "1", "from": "cart"})
    assert response["Location"] == "/cart/"
    assert CHAIRS_2 in skus(page(client))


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
    assert response.json()["message"] == "Your cart now has 10 of this, the most for one item."
    assert session_cart.quantity_of(client.session, SOFA) == 10
    response = add(client, SOFA, 1, **JSON)
    assert response.status_code == 400
    assert "You already have 10 of this in your cart" in response.json()["message"]
    for bad in ("0", "11", "-1", "two", ""):
        assert add(client, ALMIRAH_183, bad, **JSON).status_code == 400


@pytest.mark.django_db
@pytest.mark.parametrize(
    "sku, message",
    [
        (ALMIRAH_198, "Sorry, Two door steel almirah with locker, 198 cm is out of stock"),
        (LAMP, "Sorry, Brass floor lamp with fabric shade is out of stock"),
        ("STL-9999-STD", "We could not find that product."),
        ("SOF-0017-183", "We could not find that product."),
        ("STL-0017-999", "We could not find that product."),
        ("nonsense", "We could not find that product."),
    ],
)
def test_refused_skus(client, sku, message):
    response = add(client, sku, **JSON)
    assert response.status_code == 400
    assert response.json()["message"].startswith(message)


@pytest.mark.django_db
def test_without_javascript_add_goes_to_the_cart(client):
    response = add(client, SOFA, 1, follow=True)
    assert response.redirect_chain == [("/cart/", 302)]
    html = response.content.decode()
    assert '<p class="cart-notice" role="status">' in html
    assert "Three seater fabric sofa, cream added to your cart." in html
    assert f'<li class="cart-line is-added" data-cart-line="{SOFA}"' in html
    assert skus(html) == [SOFA]


@pytest.mark.django_db
def test_without_javascript_a_refusal_goes_back_with_the_reason(client):
    response = add(client, ALMIRAH_198, 1, follow=True)
    assert response.redirect_chain == [("/product/two-door-steel-almirah-with-locker/", 302)]
    assert "198 cm is out of stock, so it was not added." in response.content.decode()


@pytest.mark.django_db
def test_add_needs_csrf():
    assert add(Client(enforce_csrf_checks=True), SOFA).status_code == 403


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
    add(client, CHAIRS_2, 3)
    html = page(client)
    assert skus(html) == [SOFA, CHAIRS_2]
    assert '<p class="cart-line__variant">Set of two · ' in html
    assert "(4 items)" in html


# ---------- The phone ----------


@pytest.mark.django_db
def test_phone_bar_markup(client):
    html = page(client)
    page(client)
    total = views.summary(session_cart.sample_lines())["total"]
    bar = between(html, '<div class="cart-bar"', "</div>")
    assert '<div class="cart-bar" hidden data-cart-bar>' in bar
    assert (
        '<span class="cart-bar__label">Total before delivery</span> '
        f"<span data-cart-bar-total>{inr(total)}</span>" in bar
    )
    assert '<a class="btn btn--dark cart-bar__checkout" href="/checkout/">Checkout</a>' in bar


def test_phone_bar_rules():
    r = rules()
    assert ".cart-bar { position: fixed;" in r
    assert ".cart-bar[hidden] { display: none; }" in r
    assert ".cart-bar:not(.cart-bar--static) { display: none !important; }" in r
    code = js()
    assert "buttonGone = !entry.isIntersecting && entry.boundingClientRect.bottom < 0;" in code
    assert "}).observe(checkout);" in code and "footerShown =" in code
    # The bar follows the server's total after a coupon change.
    assert 'setAll("[data-cart-bar-total]", summary.total);' in code


def test_small_screens():
    """At 320 to 768 px nothing is wider than the screen and every button is 44 px or more."""
    r = rules()
    phone_rules = re.sub(r"@media \(min-width:[^{]*\{(?:[^{}]*\{[^}]*\})*\s*\}", "", r)
    # No fixed width wider than a 320 px screen less its gutters.
    for value in re.findall(r"(?<![-\w])(?:min-)?width: ([\d.]+)rem", phone_rules):
        assert float(value) <= 18, value
    for selector in (".cart-link", ".cart-qty__update", ".cart-summary__continue"):
        block = r.split(selector + " {")[1].split("}")[0]
        assert "min-height: var(--tap-size);" in block, selector
    assert "height: var(--tap-size);" in r.split(".cart-qty .qty__box {")[1].split("}")[0]
    assert "min-height: var(--tap-size);" in r.split(".coupon__apply {")[1].split("}")[0]
    assert "height: var(--tap-size);" in r.split(".coupon__input {")[1].split("}")[0]
    assert "min-height: 3rem;" in r.split(".coupon__toggle {")[1].split("}")[0]
    assert "min-height: 3.25rem;" in r.split(".cart-help__link {")[1].split("}")[0]
    # Long SKUs may break anywhere; names wrap only between words (test_ui.py).
    assert "overflow-wrap: anywhere;" in r.split(".cart-line__sku {")[1].split("}")[0]
    assert ".cart-layout > * { min-width: 0; }" in r


# ---------- No invented claims ----------


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/cart/", "/cart/?state=empty"])
def test_no_invented_claims(client, path):
    words = text(main(page(client, path))).lower()
    for claim in (
        "free delivery",
        "free shipping",
        "delivered by",
        "delivery by",
        "arrives",
        "in stock",
        "left in stock",
        "only 1",
        "only 2",
        "emi",
        "rating",
        "review",
        "loyalty",
        "points",
        "hurry",
        "days",
    ):
        assert claim not in words, claim


# ---------- Docs and /ui/ ----------


def test_docs():
    prd = (BASE_DIR / "docs" / "PRD.md").read_text(encoding="utf-8")
    scope = prd[prd.index("## 2. Scope") : prd.index("## 3.")]
    out = scope[scope.index("### Out of scope") :]
    assert "Coupon codes" not in out
    assert "**Change request, pending client confirmation: coupon codes**" in scope
    data_model = (BASE_DIR / "docs" / "DATA_MODEL.md").read_text(encoding="utf-8")
    assert "### Coupon allocation (S3 addition)" in data_model
    assert "**rounded down to whole rupees**" in data_model
    assert "**its share of the coupon discount**" in data_model


@pytest.mark.django_db
def test_ui_preview_has_the_cart(client, settings):
    settings.DEBUG = True
    html = page(client, "/ui/")
    assert '<h2 id="ui-cart">Cart</h2>' in html
    assert 'Coupon (<span class="code">SAMPLE10</span>)' in html and "−₹32,499" in html
    assert 'id="ui-coupon-refused-message" role="alert">' in html
    assert 'class="cart-bar cart-bar--static"' in html
    assert '<nav class="cart-panel cart-help"' in html
    assert "Picked for your cart" in html
    assert "css/cart.css" in html and "js/rail.js" in html
    assert '<p class="cart-notice" role="status">' in html and "is-added" in html
    assert '<p class="cart-notice cart-notice--error" role="alert">' in html
    assert "card-action__button--add" in html and "card-action__button--choose" in html
