"""catalog.pricing.get_variant_prices (INTEGRATION.md section 12 and C12). No database."""

import dataclasses
from decimal import Decimal
from unittest import mock

import pytest

from cart import session_cart
from catalog import sample
from catalog.pricing import MAX_SKUS, VariantPrice, get_variant_prices
from core.states import STATES
from core.tax import calculate_gst
from core.units import Unit

ALMIRAH_183 = "STL-0017-183"
ALMIRAH_198 = "STL-0017-198"  # out of stock
LAMP = "ACC-0041-STD"  # out of stock
MADE_TO_ORDER = "SOF-0007-STD"


@pytest.fixture(autouse=True)
def sample_mode(settings):
    settings.SHOW_SAMPLE_CONTENT = True


def every_variant():
    products = sample.sample_products()
    return [
        (product, variant)
        for product in products
        for variant in sample.product_page(product.slug, products).variants
    ]


def test_a_known_sku():
    assert get_variant_prices([ALMIRAH_183]) == {
        ALMIRAH_183: VariantPrice(
            unit_price=Decimal("16999.00"),
            price_includes_tax=True,
            hsn_code="9403",
            code_type="hsn",
            gst_rate=Decimal("18"),
            unit="nos",
            is_available=True,
        )
    }


@pytest.mark.parametrize(
    "sku",
    [
        "NOPE",
        "",
        "STL-0017",
        "STL-0017-999",
        "SOF-0017-183",
        "STL-9999-STD",
        "STL-0000-STD",
        "STL-\u0661-STD",
        "STL-\u00b2-STD",
        "stl-0017-183",
        " STL-0017-183",
        "PH-BASE-600",
    ],
)
def test_unknown_skus_are_left_out(sku):
    assert get_variant_prices([sku]) == {}


def test_known_and_unknown_together():
    prices = get_variant_prices(["NOPE", ALMIRAH_183, LAMP, ALMIRAH_183, "STL-0017"])
    assert list(prices) == [ALMIRAH_183, LAMP]
    assert prices[LAMP].hsn_code == "9405"


def test_out_of_stock_is_returned_as_unavailable():
    prices = get_variant_prices([ALMIRAH_198, LAMP])
    assert [prices[sku].is_available for sku in (ALMIRAH_198, LAMP)] == [False, False]
    assert prices[ALMIRAH_198].unit_price == Decimal("18499.00")


def test_made_to_order_is_available():
    _, variant = sample.variants_by_sku([MADE_TO_ORDER])[MADE_TO_ORDER]
    assert variant.made_to_order
    assert get_variant_prices([MADE_TO_ORDER])[MADE_TO_ORDER].is_available is True


def test_every_sample_variant():
    """Types, places and units, and the same price and tax as the cart."""
    variants = every_variant()
    prices = get_variant_prices([variant.sku for _, variant in variants])
    assert len(prices) == len(variants) == 95
    for product, variant in variants:
        price = prices[variant.sku]
        assert type(price.unit_price) is Decimal and type(price.gst_rate) is Decimal
        assert price.unit_price.as_tuple().exponent == -2
        assert price.unit_price == variant.price and price.is_available is variant.available
        assert price.price_includes_tax is True
        assert type(price.unit) is str and price.unit in Unit.values
        assert price.code_type in ("hsn", "sac")
        line = session_cart.Line(mock.Mock(product=product), variant, 1)
        cart_line = session_cart.tax_line(line)
        assert {name: getattr(price, name) for name in cart_line if name != "quantity"} == {
            name: value for name, value in cart_line.items() if name != "quantity"
        }


def test_the_output_goes_straight_to_calculate_gst():
    price = get_variant_prices([ALMIRAH_183])[ALMIRAH_183]
    result = calculate_gst([{**dataclasses.asdict(price), "quantity": 2}], "32")
    assert result.total == Decimal("33998.00")


def test_a_price_cannot_be_changed():
    price = get_variant_prices([ALMIRAH_183])[ALMIRAH_183]
    with pytest.raises(dataclasses.FrozenInstanceError):
        price.unit_price = Decimal("1.00")


def test_one_lookup_for_the_whole_list():
    skus = [variant.sku for _, variant in every_variant()]
    with mock.patch.object(sample, "sample_products", wraps=sample.sample_products) as read:
        assert len(get_variant_prices(skus)) == 95
    assert read.call_count == 1


def test_the_limit_is_500():
    assert MAX_SKUS == 500
    assert list(get_variant_prices([ALMIRAH_183] * 500)) == [ALMIRAH_183]
    with pytest.raises(ValueError, match="501 SKUs"):
        get_variant_prices([ALMIRAH_183] * 501)


def test_an_empty_list():
    assert get_variant_prices([]) == {}


@pytest.mark.parametrize("shown", [True, False])
@pytest.mark.parametrize(
    "skus",
    [
        None,
        ALMIRAH_183,
        (ALMIRAH_183,),
        {ALMIRAH_183},
        {ALMIRAH_183: 1},
        5,
        [5],
        [ALMIRAH_183, None],
        [b"STL-0017-183"],
        [[ALMIRAH_183]],
    ],
)
def test_anything_but_a_list_of_strings_is_refused(settings, shown, skus):
    settings.SHOW_SAMPLE_CONTENT = shown
    with pytest.raises(ValueError, match="list of strings"):
        get_variant_prices(skus)


def test_nothing_without_sample_content(settings):
    settings.SHOW_SAMPLE_CONTENT = False
    assert get_variant_prices([ALMIRAH_183, LAMP, MADE_TO_ORDER]) == {}


def test_checkout_names_states_with_state_name():
    """One function for state names: orders/ never reads the list for a name itself."""
    from orders import delivery, forms, views

    for module in (delivery, forms, views):
        assert module.state_name.__module__ == "core.tax"
        assert not hasattr(module, "STATES")
    assert delivery.SAMPLE_NOT_SERVED == {code: STATES[code] for code in ("31", "35")}
