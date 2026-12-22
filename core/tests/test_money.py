from decimal import Decimal

import pytest
from django.template import Context, Template

from core.templatetags.money import group_indian, inr, percent_off, saving


@pytest.mark.parametrize(
    "value, expected",
    [
        (0, "₹0"),
        (999, "₹999"),
        (1000, "₹1,000"),
        (100000, "₹1,00,000"),
        (124999, "₹1,24,999"),
        (12500000, "₹1,25,00,000"),
        (Decimal("1499.50"), "₹1,499.50"),
        ("1499.50", "₹1,499.50"),
        (Decimal("1499.00"), "₹1,499"),
        (Decimal("0.05"), "₹0.05"),
        (Decimal("99999.995"), "₹1,00,000"),  # Rounded half up to paise.
        (Decimal("10.005"), "₹10.01"),
        (Decimal("1234567890"), "₹1,23,45,67,890"),
        (-2500, "\u2212₹2,500"),
    ],
)
def test_inr_formats_the_indian_way(value, expected):
    assert inr(value) == expected


@pytest.mark.parametrize("value", [None, ""])
def test_inr_blank_gives_blank(value):
    assert inr(value) == ""


@pytest.mark.parametrize("value", [1499.5, 0.0, True])
def test_inr_rejects_floats_and_booleans(value):
    with pytest.raises(TypeError):
        inr(value)


@pytest.mark.parametrize("value", ["abc", "NaN", "Infinity"])
def test_inr_rejects_text_that_is_not_an_amount(value):
    with pytest.raises(ValueError):
        inr(value)


def test_group_indian():
    assert group_indian("1") == "1"
    assert group_indian("1234") == "1,234"
    assert group_indian("123456") == "1,23,456"


def test_saving():
    assert saving(Decimal("149999"), Decimal("124999")) == Decimal("25000")
    assert saving(Decimal("100"), Decimal("100")) == ""
    assert saving(Decimal("90"), Decimal("100")) == ""
    assert saving(None, Decimal("100")) == ""


def test_filters_in_a_template():
    html = Template("{% load money %}{{ a|inr }} {{ mrp|saving:price|inr }}").render(
        Context({"a": 124999, "mrp": Decimal("129999"), "price": Decimal("124999")})
    )
    assert html == "₹1,24,999 ₹5,000"


def test_price_block_shows_mrp_and_saving_only_when_lower():
    from django.template.loader import render_to_string

    html = render_to_string("components/price.html", {"price": 124999, "mrp": 129999})
    assert "₹1,24,999" in html
    assert '<s class="price__mrp"><span class="visually-hidden">MRP </span>₹1,29,999</s>' in html
    # "N% off" in green, on cards and on the product page ("large"). No "Save ₹…" line.
    assert '<span class="price__off">3% off</span>' in html and "Save" not in html
    large = render_to_string(
        "components/price.html", {"price": 124999, "mrp": 129999, "size": "large"}
    )
    assert '<span class="price__off">3% off</span>' in large and "Save" not in large

    html = render_to_string("components/price.html", {"price": 124999, "mrp": 124999})
    assert "price__mrp" not in html
    assert "Save" not in html

    html = render_to_string("components/price.html", {"price": 124999})
    assert "price__mrp" not in html


@pytest.mark.parametrize(
    "mrp, price, expected",
    [
        ("39999", "33999", 15),  # 15.0004%: rounded down.
        ("17999", "15299", 15),
        ("9999", "8999", 10),
        ("1000", "999", ""),  # Under 1%.
        ("1000", "1000", ""),
        ("1000", "1200", ""),
        (None, "1000", ""),
        ("1999", "1000", 49),  # 49.97%: never rounded up to 50.
    ],
)
def test_percent_off_is_rounded_down(mrp, price, expected):
    assert percent_off(mrp, price) == expected
