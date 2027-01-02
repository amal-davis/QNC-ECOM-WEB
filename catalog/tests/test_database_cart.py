"""S2 milestone 7: the cart, checkout and home page on the real products, and the planner's prices.
The page tests in core/tests/test_cart_page.py, test_checkout.py and test_home.py run on both
sources too. Here is what only real rows have: stock, products that disappear, and real tax
codes."""

import re
from decimal import Decimal
from pathlib import Path
from unittest import mock

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from cart import session_cart
from catalog import pricing
from catalog.models import Product, ProductImage, ProductVariant
from catalog.pricing import VariantPrice, get_variant_prices
from catalog.tests.factory import add_products, copy_menu, copy_samples
from core.tax import calculate_gst
from core.templatetags.money import inr
from core.tests.test_checkout import KARNATAKA, KERALA, to_review

pytestmark = pytest.mark.django_db
JSON = {"HTTP_ACCEPT": "application/json"}


@pytest.fixture(autouse=True)
def database_source(settings):
    settings.CATALOGUE_SOURCE = "database"


@pytest.fixture
def places():
    return copy_menu()


@pytest.fixture
def locker(places):
    """A locker with three in stock. Its SKU is LOCKER-STD."""
    return add_products(
        [{"sku": "LOCKER", "name": "Locker", "slug": "locker", "price": 5000, "stock_qty": 3,
          "category": places["steel/lockers"]}]
    )[0]  # fmt: skip


@pytest.fixture
def stool(places):
    return add_products(
        [{"sku": "STOOL", "name": "Stool", "slug": "stool", "price": 900, "stock_qty": 50,
          "category": places["steel/lockers"]}]
    )[0]  # fmt: skip


@pytest.fixture
def user():
    return get_user_model().objects.create_user("asha@example.com", "teak-almirah-42")


def add(client, sku, quantity=1, **extra):
    return client.post("/cart/add/", {"variant": sku, "quantity": quantity}, **(extra or JSON))


def update(client, sku, quantity, **extra):
    data = {"action": "update", "sku": sku, "quantity": quantity}
    return client.post("/cart/", data, **extra)


def get(client, path="/cart/"):
    response = client.get(path)
    assert response.status_code == 200, path
    return response.content.decode()


def in_cart(client):
    return client.session.get("cart", {}).get("items", [])


def notices(html):
    found = re.findall(r'<p class="(?:cart|co)-notice[^>]*>(.*?)</p>', html, flags=re.S)
    return [re.sub(r"<[^>]+>", "", text).strip() for text in found]


def variants(**changes):
    ProductVariant.objects.filter(**changes.pop("which", {})).update(**changes)


# ---------- What the cart refuses ----------


@pytest.mark.parametrize(
    "change",
    [
        lambda p: Product.objects.filter(pk=p.pk).update(is_active=False),
        lambda p: Product.objects.filter(pk=p.pk).update(
            is_active=False, archived_at=timezone.now()
        ),
        lambda p: Product.objects.filter(pk=p.pk).update(unit="rft"),
        lambda p: Product.objects.filter(pk=p.pk).update(unit="sqft"),
        lambda p: p.variants.update(is_active=False),
    ],
    ids=["hidden", "archived", "running feet", "square feet", "variant off"],
)
def test_what_the_shop_does_not_sell(client, locker, stool, change):
    add(client, "LOCKER-STD", 2)
    add(client, "STOOL-STD")
    Product.objects.filter(pk=locker.pk).update(name="Locker & stand")
    # update() is past the guards on purpose: how it came to be so doesn't matter here.
    with (
        mock.patch.object(type(Product.objects.all()), "guarded", ()),
        mock.patch.object(type(ProductVariant.objects.all()), "guarded", ()),
    ):
        change(locker)
    # In the cart already: taken out, and said once.
    html = get(client)
    gone = "Locker &amp; stand is no longer sold, so we took it out of your cart."
    assert notices(html) == [gone]
    assert in_cart(client) == [["STOOL-STD", 1]]
    assert notices(get(client)) == []
    # A new one is refused.
    answer = add(client, "LOCKER-STD")
    assert answer.status_code == 400
    assert answer.json()["message"] == (
        "Sorry, Locker & stand is no longer sold, so it was not added."
    )
    assert in_cart(client) == [["STOOL-STD", 1]]


@pytest.mark.parametrize("sku", ["NOPE", "locker-std", "LOCKER", "", "STL-0017-183"])
def test_unknown_skus(client, locker, sku):
    answer = add(client, sku)
    assert answer.status_code == 400 and in_cart(client) == []
    assert answer.json()["message"] == (
        "We could not find that product. Please choose it again from the shop."
    )


def test_a_hidden_category_is_not_sold(client, locker, django_capture_on_commit_callbacks):
    add(client, "LOCKER-STD")
    with django_capture_on_commit_callbacks(execute=True):
        locker.category.is_active = False
        locker.category.save()
    assert notices(get(client)) == ["Locker is no longer sold, so we took it out of your cart."]


def test_out_of_stock(client, locker, stool):
    add(client, "LOCKER-STD", 2)
    variants(which={"sku": "LOCKER-STD"}, stock_qty=0)
    html = get(client)
    assert notices(html) == ["Locker is out of stock now, so we took it out of your cart."]
    assert "Your cart is empty" in html and in_cart(client) == []
    answer = add(client, "LOCKER-STD")
    assert answer.status_code == 400
    assert answer.json()["message"] == "Sorry, Locker is out of stock, so it was not added."


def test_made_to_order_needs_no_stock(client, locker):
    variants(track_stock=False, stock_qty=0)
    assert add(client, "LOCKER-STD", 10).status_code == 200
    html = get(client)
    assert 'data-cart-max="10"' in html and "data-cart-stock" not in html
    assert in_cart(client) == [["LOCKER-STD", 10]] and "Made to order" in html


# ---------- The quantity is never above the stock ----------


def test_adding_more_than_the_stock(client, locker):
    answer = add(client, "LOCKER-STD", 7)
    assert answer.status_code == 200 and answer.json()["count"] == 3
    assert answer.json()["message"] == "Your cart now has 3 of this. That is all we have."
    answer = add(client, "LOCKER-STD")
    assert answer.status_code == 400
    assert answer.json()["message"] == (
        "You already have 3 of this in your cart. That is all we have."
    )
    assert in_cart(client) == [["LOCKER-STD", 3]]


def test_the_line_says_when_it_is_all_the_stock(client, locker):
    add(client, "LOCKER-STD", 2)
    html = get(client)
    assert 'data-cart-max="3"' in html and 'min="0" max="3"' in html
    note = '<p class="cart-line__stock"{} data-cart-stock>We have only 3 of this.</p>'
    assert note.format(" hidden") in html
    update(client, "LOCKER-STD", 3)
    html = get(client)
    assert note.format("") in html
    assert re.search(r'value="1"[^>]*data-cart-step="1" disabled', html)
    # No limit to speak of: ten or more.
    variants(stock_qty=10)
    assert "data-cart-stock" not in get(client)


def test_changing_the_quantity_to_more_than_the_stock(client, locker):
    add(client, "LOCKER-STD")
    answer = update(client, "LOCKER-STD", 9, **JSON).json()
    assert answer["ok"] and answer["count"] == 3
    assert answer["reload"] is True  # the page is not what the cart holds
    only = "We have only 3 of Locker, so we changed the quantity."
    assert notices(get(client)) == [only]
    answer = update(client, "LOCKER-STD", 2, **JSON).json()
    assert answer["reload"] is False and answer["count"] == 2
    assert notices(get(client)) == []


def test_the_stock_falls_later(client, locker):
    add(client, "LOCKER-STD", 3)
    variants(stock_qty=1)
    html = get(client)
    assert notices(html) == ["We have only 1 of Locker, so we changed the quantity."]
    assert in_cart(client) == [["LOCKER-STD", 1]]
    assert "1 item</span>" in html or ", 1 item<" in html


def test_undo_puts_back_no_more_than_the_stock(client, locker):
    add(client, "LOCKER-STD", 3)
    client.post("/cart/", {"action": "remove", "sku": "LOCKER-STD"}, **JSON)
    variants(stock_qty=2)
    back = {"action": "restore", "sku": "LOCKER-STD", "quantity": 3, "position": 0}
    answer = client.post("/cart/", back, **JSON).json()
    assert answer["reload"] is True and in_cart(client) == [["LOCKER-STD", 2]]


def test_several_changes_at_once_and_old_sample_carts(client, locker, stool):
    """A cart from when the shop showed the samples."""
    session = client.session
    session["cart"] = {
        "items": [["STL-0017-183", 1], ["SOF-0049-STD", 2], ["LOCKER-STD", 8], ["STOOL-STD", 1]],
        "opened": True,
        "coupon": "",
    }
    session.save()
    assert notices(get(client)) == [
        "An item is no longer sold, so we took it out of your cart.",
        "We have only 3 of Locker, so we changed the quantity.",
    ]
    assert in_cart(client) == [["LOCKER-STD", 3], ["STOOL-STD", 1]]


def test_clearing_the_cart_forgets_what_changed(client, locker):
    add(client, "LOCKER-STD", 3)
    variants(stock_qty=1)
    client.post("/cart/", {"action": "clear"})
    assert notices(get(client)) == []


def test_no_sample_cart_on_the_real_products(client, locker):
    html = get(client)
    assert "Your cart is empty" in html and "data-cart-line=" not in html


def test_the_cart_works_without_sample_content(client, locker, settings):
    settings.SHOW_SAMPLE_CONTENT = False
    assert add(client, "LOCKER-STD").status_code == 200
    html = get(client)
    assert 'data-cart-line="LOCKER-STD"' in html
    assert "Apply coupon code" not in html and "SAMPLE" not in html
    answer = client.post("/cart/", {"action": "coupon", "code": "SAMPLE500"}, **JSON)
    assert answer.status_code == 400


# ---------- What a line shows ----------


def test_a_line_shows_the_chosen_variant(client, places):
    product = add_products(
        [{"sku": "BED", "name": "Bed", "slug": "bed", "category": places["wooden/beds"],
          "pictures": 3, "variants": [
              {"sku": "BED-Q", "size_label": "Queen", "price": "48999.50"},
              {"sku": "BED-K", "size_label": "King", "price": 56999},
          ]}]
    )[0]  # fmt: skip
    king = ProductVariant.objects.get(sku="BED-K")
    ProductImage.objects.filter(product=product, sort_order=2).update(variant=king)
    add(client, "BED-K")
    add(client, "BED-Q")
    html = get(client)
    first, second = html.split("data-cart-line=")[1:3]
    assert 'href="/product/bed/?variant=BED-K"' in first
    assert f"/media/products/{product.pk}-2/" in first  # the king's own photo
    assert f"/media/products/{product.pk}-0/" in second
    assert '<p class="cart-line__variant">King</p>' in first  # no material: no dot
    assert "₹48,999.50" in second


def test_the_money_comes_from_calculate_gst(client, user, places):
    """Real tax codes, two rates and paise, in the cart and for two delivery states."""
    add_products(
        [
            {"sku": "A", "slug": "a", "name": "A", "category": places["steel/lockers"],
             "price": "4999.99", "gst_rate": 12, "hsn_code": "9403"},
            {"sku": "B", "slug": "b", "name": "B", "category": places["sofas/recliners"],
             "price": 1000, "gst_rate": 18, "hsn_code": "9401", "unit": "set"},
        ]
    )  # fmt: skip
    client.force_login(user)
    add(client, "A-STD", 3)
    add(client, "B-STD", 2)
    lines = [
        {"unit_price": Decimal("4999.99"), "quantity": 3, "hsn_code": "9403"},
        {"unit_price": Decimal(1000), "quantity": 2, "hsn_code": "9401"},
    ]
    for line, rate in zip(lines, (12, 18), strict=True):
        line.update(code_type="hsn", gst_rate=Decimal(rate), price_includes_tax=True)
    with mock.patch("cart.views.calculate_gst", wraps=calculate_gst) as worked_out:
        get(client)
    assert mock.call(lines, "32") in worked_out.call_args_list
    for address in (KERALA, KARNATAKA):
        to_review(client, address)
        response = client.get("/checkout/")
        # The delivery charge is taxed at the highest rate in the cart, with that line's code.
        delivery = {**lines[1], "unit_price": Decimal(1500), "quantity": 1}
        wanted = calculate_gst([*lines, delivery], address["state_code"])
        numbers = response.context["n"]
        for key, value in (
            ("total", wanted.total), ("taxable", wanted.taxable_total), ("igst", wanted.igst_total),
            ("cgst", wanted.cgst_total), ("sgst", wanted.sgst_total),
        ):  # fmt: skip
            assert numbers[key] == value, (address["city"], key)


def test_the_same_queries_with_1_and_20_lines(client, places):
    add_products(
        [
            {"name": f"Locker {n}", "category": places["steel/lockers"], "price": 100 + n}
            for n in range(30)
        ],
        pictures=3,
    )
    skus = list(ProductVariant.objects.values_list("sku", flat=True)[:20])
    counts = []
    for chosen in (skus[:1], skus):
        for sku in chosen:
            add(client, sku)
        get(client)
        with CaptureQueriesContext(
            connection,
        ) as queries:
            get(client)
        counts.append(len(queries))
    assert counts[0] == counts[1] <= 16


# ---------- Checkout ----------


def test_a_product_sells_out_during_checkout(client, user, locker, stool):
    client.force_login(user)
    add(client, "LOCKER-STD")
    add(client, "STOOL-STD")
    to_review(client)
    variants(which={"sku": "LOCKER-STD"}, stock_qty=0)
    # In the background the page is told to load again, which says what happened.
    answer = client.post("/checkout/", {"step": "review", "agree": "on"}, **JSON).json()
    assert answer == {"ok": False, "redirect": "/checkout/"}
    html = get(client, "/checkout/")
    assert notices(html) == ["Locker is out of stock now, so we took it out of your cart."]
    assert notices(get(client, "/checkout/")) == []
    # The delivery step has to be confirmed again, for the new cart.
    assert 'id="step-delivery" aria-current="step"' in html


def test_everything_sells_out_during_checkout(client, user, locker):
    client.force_login(user)
    add(client, "LOCKER-STD")
    to_review(client)
    variants(stock_qty=0)
    response = client.get("/checkout/")
    assert response.status_code == 302 and response.url == "/cart/"
    assert notices(get(client)) == ["Locker is out of stock now, so we took it out of your cart."]


@pytest.mark.parametrize("stock", [0, 1])
def test_nothing_is_paid_for_that_is_not_there(client, user, locker, stool, stock):
    client.force_login(user)
    add(client, "LOCKER-STD", 2)
    add(client, "STOOL-STD")
    to_review(client)
    client.post("/checkout/", {"step": "review", "agree": "on"})
    assert client.get("/checkout/pay/").status_code == 200
    variants(which={"sku": "LOCKER-STD"}, stock_qty=stock)
    response = client.post("/checkout/pay/", {"outcome": "paid"})
    assert response.status_code == 302 and response.url.startswith("/checkout/")
    assert "sample_orders" not in client.session and "STOOL-STD" in dict(in_cart(client))
    assert len(notices(get(client, "/checkout/"))) == 1


def test_an_order_shows_the_real_products(client, user, locker):
    client.force_login(user)
    add(client, "LOCKER-STD", 2)
    to_review(client)
    client.post("/checkout/", {"step": "review", "agree": "on"})
    response = client.post("/checkout/pay/", {"outcome": "paid"}, follow=True)
    html = response.content.decode()
    assert '<a class="co-item__name" href="/product/locker/">Locker</a>' in html
    assert in_cart(client) == []
    # The sample orders have sample products, which have no page here.
    html = get(client, "/accounts/orders/")
    assert "Locker" in html and "Two door steel almirah with locker" in html
    first = re.findall(r'href="(/order/[^"]+)"', html)[1]
    html = get(client, first)
    assert '<span class="co-item__name">' in html
    assert 'class="co-item__name" href' not in html


def test_no_delivery_charge_without_samples(client, user, locker, settings):
    """Until the delivery rules (S3) nobody can pay, and nothing is made up."""
    settings.SHOW_SAMPLE_CONTENT = False
    client.force_login(user)
    add(client, "LOCKER-STD")
    with mock.patch("orders.views.checkout_open", return_value=True):
        to_review(client)
        html = get(client, "/checkout/")
        response = client.post("/checkout/pay/", {"outcome": "paid"})
    assert "Delivery charges are not set up yet." in html
    assert response.url.startswith("/checkout/")


# ---------- "Picked for your cart" and the home page ----------


def test_picks_come_from_the_same_places(client, places):
    add_products(
        {"sku": sku, "name": name, "slug": sku.lower(), "category": places[path], "price": 100,
         **more}
        for sku, name, path, more in (
            ("IN", "In the cart", "steel/lockers", {}),
            ("FAR", "Another category", "sofas/recliners", {"is_featured": True}),
            ("WIDER", "Same category", "steel/cots", {"is_featured": True}),
            ("NEAR", "Same place", "steel/lockers", {}),
            ("OUT", "Sold out", "steel/lockers", {"stock_qty": 0}),
            ("TWO", "Two sizes", "steel/lockers", {"variants": [
                {"sku": "TWO-1", "price": 1, "size_label": "1"},
                {"sku": "TWO-2", "price": 2, "size_label": "2"}]}),
        )
    )  # fmt: skip
    for row in Product.objects.filter(sku="TWO"):
        assert row.variants.count() == 2

    def picks(html):
        rail = html[html.index('id="picks-list"') :]
        return re.findall(r'href="/product/([a-z]+)/"', rail[: rail.index("</ul>")])

    html = get(client)
    assert list(dict.fromkeys(picks(html))) == ["far", "wider", "in", "near", "two"]  # featured
    add(client, "IN-STD")
    html = get(client)
    assert list(dict.fromkeys(picks(html))) == ["near", "two", "wider"]
    assert 'name="variant" value="NEAR-STD"' in html and 'value="TWO-1"' not in html


def test_the_home_page_shows_real_products(client, places, settings):
    rows = [
        ("Plain", {}),
        ("Sold out", {"is_featured": True, "stock_qty": 0}),
        ("Chosen", {"is_featured": True}),
        ("Made for you", {"track_stock": False}),
        ("For the planner", {"is_featured": True, "unit": "sqft"}),
        ("Hidden", {"is_featured": True, "is_active": False}),
        ("Third", {}),
        ("Fourth", {}),
        ("Fifth", {}),
    ]
    add_products(
        {"name": name, "category": places["steel/lockers"], "price": 5000, **more}
        for name, more in rows
    )
    variants(which={"track_stock": False}, lead_time_days=21)

    def cards(html):
        found = re.findall(r'<article class="product-card">.*?</article>', html, flags=re.S)
        return [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", card)).strip() for card in found]

    for shown in (True, False):  # the real products don't need the sample content
        settings.SHOW_SAMPLE_CONTENT = shown
        found = cards(get(client, "/"))
        assert [re.sub(r"^Product photo ", "", card) for card in found] == [
            "Chosen Price ₹5,000 In stock",
            "Plain Price ₹5,000 In stock",
            "Made for you Price ₹5,000 Made to order, 21 days",
            "Third Price ₹5,000 In stock",
        ]
    ProductVariant.objects.update(stock_qty=0, track_stock=True)
    assert 'id="home-products"' not in get(client, "/")


def test_the_preview_page_stays_on_the_samples(client, settings):
    settings.DEBUG = settings.SHOW_SAMPLE_CONTENT = True
    html = get(client, "/ui/")
    assert "Two door steel almirah with locker" in html and 'data-cart-line="STL-0017-183"' in html


# ---------- get_variant_prices: the contract with the planner (INTEGRATION.md C12) ----------


def test_a_real_variant(locker):
    assert get_variant_prices(["LOCKER-STD"]) == {
        "LOCKER-STD": VariantPrice(
            unit_price=Decimal("5000.00"), price_includes_tax=True, hsn_code="9403",
            code_type="hsn", gst_rate=Decimal("18.00"), unit="nos", is_available=True,
        )
    }  # fmt: skip


def test_500_skus_in_one_query(places):
    add_products(
        {"name": "L", "category": places["steel/lockers"], "price": f"{100 + n}.05"}
        for n in range(500)
    )
    skus = list(ProductVariant.objects.order_by("-pk").values_list("sku", flat=True))
    assert len(skus) == 500
    with CaptureQueriesContext(connection) as queries:
        prices = get_variant_prices(skus)
    assert len(queries) == 1 and list(prices) == skus  # in the order asked for
    for price in prices.values():
        assert type(price.unit_price) is Decimal and price.unit_price.as_tuple().exponent == -2
        assert type(price.gst_rate) is Decimal and type(price.unit) is str
    assert get_variant_prices(skus[:1] * 500) == {skus[0]: prices[skus[0]]}
    with pytest.raises(ValueError, match="501 SKUs"):
        get_variant_prices([*skus, "ONE-MORE"])
    for wrong in (None, "LOCKER", ("LOCKER",), [5], [None]):
        with pytest.raises(ValueError, match="list of strings"):
            get_variant_prices(wrong)


def test_unknown_skus_and_wrong_capitals_are_left_out(locker):
    wrong = ["NOPE", "", "locker-std", "Locker-STD", " LOCKER-STD", "LOCKER-STD ", "LOCKER",
             "LÓCKER-STD", "STL-0017-183"]  # fmt: skip
    assert get_variant_prices(wrong) == {}
    assert list(get_variant_prices([*wrong, "LOCKER-STD"])) == ["LOCKER-STD"]
    with CaptureQueriesContext(connection) as queries:
        assert get_variant_prices([]) == {}
    assert len(queries) == 0


@pytest.mark.parametrize(
    "product, variant, available",
    [
        ({}, {}, True),
        ({}, {"stock_qty": 0}, False),
        ({}, {"stock_qty": 0, "track_stock": False}, True),
        ({}, {"is_active": False}, False),
        ({"is_active": False}, {}, False),
        ({"is_active": False, "archived_at": timezone.now()}, {"track_stock": False}, False),
    ],
)
def test_availability(places, product, variant, available):
    """Hidden and archived variants are in the result, as not available."""
    row = {"sku": "X", "price": 1, "stock_qty": 1, **variant}
    add_products([{"name": "X", "category": places["steel/lockers"], "variants": [row], **product}])
    price = get_variant_prices(["X"])["X"]
    assert price.is_available is available and price.unit_price == Decimal("1.00")


@pytest.mark.parametrize("unit", ["nos", "rft", "sqft", "set"])
def test_every_unit_is_for_the_planner(client, places, unit):
    """Only numbers and sets are for the shop."""
    add_products([{"sku": "P", "name": "P", "category": places["steel/lockers"], "price": 420,
                   "unit": unit, "hsn_code": "995414", "code_type": "sac"}])  # fmt: skip
    price = get_variant_prices(["P-STD"])["P-STD"]
    assert (price.unit, price.code_type, price.is_available) == (unit, "sac", True)
    assert add(client, "P-STD").status_code == (200 if unit in ("nos", "set") else 400)


def test_a_draft_without_its_tax_details_has_no_price(places):
    add_products(
        {"sku": sku, "name": sku, "category": places["steel/lockers"], "price": 1,
         "is_active": False, **more}
        for sku, more in (
            ("NO-CODE", {"hsn_code": "", "code_type": ""}), ("NO-RATE", {"gst_rate": None}),
            ("READY", {}),
        )
    )  # fmt: skip
    prices = get_variant_prices(["NO-CODE-STD", "NO-RATE-STD", "READY-STD"])
    assert list(prices) == ["READY-STD"] and prices["READY-STD"].is_available is False


def test_the_planner_gets_real_prices_without_sample_content(locker, settings):
    settings.SHOW_SAMPLE_CONTENT = False
    assert list(get_variant_prices(["LOCKER-STD"])) == ["LOCKER-STD"]


def test_the_same_prices_on_both_sources(settings):
    copy_samples()
    skus = list(ProductVariant.objects.values_list("sku", flat=True))
    found = get_variant_prices(skus)
    settings.CATALOGUE_SOURCE = "sample"
    assert len(found) == 95 and found == get_variant_prices(skus)


def test_the_cart_and_the_planner_agree(client, locker):
    add(client, "LOCKER-STD")
    (line,) = session_cart.lines(client.session)
    price = get_variant_prices(["LOCKER-STD"])["LOCKER-STD"]
    for key, value in session_cart.tax_line(line).items():
        assert key == "quantity" or getattr(price, key) == value, key


def test_get_price_is_the_only_source(client, locker):
    """One place says what a variant costs: a lower price there is the price everywhere."""
    real = pricing.Price

    def half(variants):
        return {v.pk: real(v.price, v.price / 2) for v in variants}

    variant = locker.variants.get()
    assert pricing.get_price(variant) == real(Decimal("5000.00"), Decimal("5000.00"))
    with (
        mock.patch("catalog.pricing.get_prices", half),
        mock.patch("catalog.database.get_prices", half),
    ):
        assert get_variant_prices(["LOCKER-STD"])["LOCKER-STD"].unit_price == Decimal("2500.00")
        add(client, "LOCKER-STD")
        assert "₹2,500" in get(client) and "₹2,500" in get(client, "/product/locker/")


def test_the_cart_script_follows_the_stock():
    script = Path("static/js/cart.js").read_text(encoding="utf-8")
    assert 'return Number(line.getAttribute("data-cart-max")) || MAX;' in script
    assert "Math.min(limitOf(line), Math.max(0, value))" in script
    assert "if (stock) stock.hidden = quantity < limitOf(line);" in script
    assert "if (answer && answer.reload) window.location.reload();" in script
    # The product page says why fewer were added.
    product = Path("static/js/product.js").read_text(encoding="utf-8")
    assert "/the most for one item|all we have/" in product


def test_a_very_large_order_fits():
    """A crore or more: smaller on the payment page and the bar, whose button says only Pay."""
    bar = Path("templates/orders/_bar.html").read_text(encoding="utf-8")
    assert "{% if amount|length < 12 %} {{ amount }}{% endif %}" in bar
    assert inr(Decimal("9999999")) == "₹99,99,999" and len(inr(Decimal("10000000"))) == 12
