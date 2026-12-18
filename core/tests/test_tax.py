"""Tests for core.tax.calculate_gst.

None of these tests has the django_db mark, so pytest-django refuses any database query.
That proves calculate_gst makes none.
"""

import decimal
import random
from decimal import Decimal as D

import pytest

from core.tax import GstInputError, calculate_gst

KERALA = "32"
KARNATAKA = "29"


def line(**changes):
    values = {
        "unit_price": D("10000.00"),
        "quantity": 1,
        "hsn_code": "94036000",
        "code_type": "hsn",
        "gst_rate": D("18.00"),
        "price_includes_tax": True,
    }
    return values | changes


def amounts(result_line):
    r = result_line
    return (r.taxable_value, r.cgst, r.sgst, r.igst, r.line_total)


@pytest.fixture(autouse=True)
def seller_in_kerala(settings):
    settings.SELLER_STATE_CODE = KERALA


# Every row of the table in DATA_MODEL.md section 2.
@pytest.mark.parametrize(
    "price, qty, rate, includes, state, taxable, cgst, sgst, igst, total",
    [
        ("24999.00", 1, "18", True, "32", "21185.60", "1906.70", "1906.70", "0.00", "24999.00"),
        ("24999.00", 1, "18", True, "29", "21185.59", "0.00", "0.00", "3813.41", "24999.00"),
        ("24999.00", 3, "18", True, "32", "63556.78", "5720.11", "5720.11", "0.00", "74997.00"),
        ("10000.00", 2, "18", False, "32", "20000.00", "1800.00", "1800.00", "0.00", "23600.00"),
        ("10000.00", 2, "18", False, "29", "20000.00", "0.00", "0.00", "3600.00", "23600.00"),
        ("999.99", 1, "5", False, "32", "999.99", "25.00", "25.00", "0.00", "1049.99"),
        ("1499.00", 1, "5", True, "32", "1427.62", "35.69", "35.69", "0.00", "1499.00"),
    ],
)
def test_data_model_table(price, qty, rate, includes, state, taxable, cgst, sgst, igst, total):
    result = calculate_gst(
        [line(unit_price=D(price), quantity=qty, gst_rate=D(rate), price_includes_tax=includes)],
        state,
    )
    assert amounts(result.lines[0]) == (D(taxable), D(cgst), D(sgst), D(igst), D(total))
    assert result.total == D(total)


# Planner lines: 18% GST, prices exclude GST.
HSN = ("94036000", "hsn")
SAC = ("995469", "sac")


@pytest.mark.parametrize(
    "price, qty, code, state, taxable, cgst, sgst, igst, total",
    [
        ("850.00", "12.5", HSN, "32", "10625.00", "956.25", "956.25", "0", "12537.50"),
        ("850.00", "12.5", HSN, "29", "10625.00", "0", "0", "1912.50", "12537.50"),
        ("145.50", "33.333", HSN, "32", "4849.95", "436.50", "436.50", "0", "5722.95"),
        ("1500.00", "1", SAC, "32", "1500.00", "135.00", "135.00", "0", "1770.00"),
    ],
)
def test_planner_lines(price, qty, code, state, taxable, cgst, sgst, igst, total):
    planner_line = line(
        unit_price=D(price),
        quantity=D(qty),
        hsn_code=code[0],
        code_type=code[1],
        gst_rate=D("18"),
        price_includes_tax=False,
    )
    result = calculate_gst([planner_line], state)
    assert amounts(result.lines[0]) == (D(taxable), D(cgst), D(sgst), D(igst), D(total))


def test_tax_is_rounded_per_line_not_on_the_total():
    # Each line: 4849.95 x 9% = 436.4955, rounded to 436.50. On the total it would be
    # 9699.90 x 9% = 872.991, rounded to 872.99.
    planner_line = line(
        unit_price=D("145.50"), quantity=D("33.333"), gst_rate=D("18"), price_includes_tax=False
    )
    result = calculate_gst([planner_line, planner_line], KERALA)
    assert result.cgst_total == D("873.00")
    assert result.sgst_total == D("873.00")
    assert result.taxable_total == D("9699.90")
    assert result.total == D("11445.90")


def test_one_call_mixing_inclusive_and_exclusive_hsn_and_sac():
    lines = [
        line(unit_price=D("24999.00"), quantity=1, price_includes_tax=True),
        line(
            unit_price=D("850.00"),
            quantity=D("12.5"),
            price_includes_tax=False,
            hsn_code="9403",
        ),
        line(
            unit_price=D("1500.00"),
            quantity=1,
            hsn_code="995469",
            code_type="sac",
            price_includes_tax=False,
        ),
        line(
            unit_price=D("1499.00"),
            quantity=1,
            gst_rate=D("5"),
            hsn_code="9954",
            code_type="sac",
            price_includes_tax=True,
        ),
    ]
    result = calculate_gst(lines, KERALA)
    assert [amounts(r) for r in result.lines] == [
        (D("21185.60"), D("1906.70"), D("1906.70"), D("0.00"), D("24999.00")),
        (D("10625.00"), D("956.25"), D("956.25"), D("0.00"), D("12537.50")),
        (D("1500.00"), D("135.00"), D("135.00"), D("0.00"), D("1770.00")),
        (D("1427.62"), D("35.69"), D("35.69"), D("0.00"), D("1499.00")),
    ]
    assert result.taxable_total == D("34738.22")
    assert result.cgst_total == result.sgst_total == D("3033.64")
    assert result.igst_total == D("0.00")
    assert result.tax_total == D("6067.28")
    assert result.total == D("40805.50")


def test_other_state_gives_igst_only_on_every_line():
    lines = [line(), line(price_includes_tax=False, hsn_code="995469", code_type="sac")]
    result = calculate_gst(lines, KARNATAKA)
    assert result.cgst_total == result.sgst_total == D("0.00")
    assert result.igst_total == D("1525.42") + D("1800.00")


def test_seller_state_comes_from_settings(settings):
    settings.SELLER_STATE_CODE = KARNATAKA
    assert calculate_gst([line()], KARNATAKA).igst_total == D("0.00")
    assert calculate_gst([line()], KERALA).cgst_total == D("0.00")


def random_lines(seed, count):
    rng = random.Random(seed)
    return [
        line(
            unit_price=D(rng.randint(0, 5_000_000)) / 100,
            quantity=D(rng.randint(1, 50_000)) / 1000,
            gst_rate=D(rng.choice(["0", "1", "1.5", "3", "5", "12", "18", "28", "40"])),
            price_includes_tax=rng.choice([True, False]),
        )
        for _ in range(count)
    ]


@pytest.mark.parametrize("state", [KERALA, KARNATAKA])
@pytest.mark.parametrize("seed", range(20))
def test_rules_hold_for_many_random_lines(seed, state):
    lines = random_lines(seed, 10)
    result = calculate_gst(lines, state)

    for given, out in zip(lines, result.lines, strict=True):
        assert out.cgst == out.sgst
        if state == KERALA:
            assert out.igst == 0
        else:
            assert out.cgst == 0
        assert out.line_total == out.taxable_value + out.cgst + out.sgst + out.igst
        for value in amounts(out):
            assert value == value.quantize(D("0.01"))
        if given["price_includes_tax"]:
            gross = (given["unit_price"] * given["quantity"]).quantize(D("0.01"), "ROUND_HALF_UP")
            assert out.line_total == gross

    assert result.taxable_total == sum(r.taxable_value for r in result.lines)
    assert result.cgst_total == sum(r.cgst for r in result.lines)
    assert result.sgst_total == sum(r.sgst for r in result.lines)
    assert result.igst_total == sum(r.igst for r in result.lines)
    assert result.tax_total == result.cgst_total + result.sgst_total + result.igst_total
    assert result.total == sum(r.line_total for r in result.lines)
    assert result.total == result.taxable_total + result.tax_total


def test_caller_decimal_precision_does_not_change_the_result():
    lines = [line(unit_price=D("987654.32")), line(unit_price=D("123456.78"))]
    expected = calculate_gst(lines, KERALA)
    with decimal.localcontext() as caller:
        caller.prec = 6
        caller.rounding = decimal.ROUND_DOWN
        caller.traps[decimal.Inexact] = True
        result = calculate_gst(lines, KERALA)
    assert result.total == D("1111111.10")
    assert result == expected


def test_inclusive_line_total_equals_unit_price_times_quantity():
    result = calculate_gst([line(unit_price=D("1234.56"), quantity=D("7"))], KERALA)
    assert result.lines[0].line_total == D("1234.56") * 7


def test_whole_number_and_decimal_quantities_are_accepted():
    as_int = calculate_gst([line(quantity=3)], KERALA)
    as_decimal = calculate_gst([line(quantity=D("3.000"))], KERALA)
    assert as_int == as_decimal


def test_extra_keys_are_ignored():
    extra = line(unit="sqft", sku="KIT-0001", title="Base unit", meta={"a": 1})
    assert calculate_gst([extra], KERALA) == calculate_gst([line()], KERALA)


def test_zero_rate_and_zero_price_give_no_tax():
    result = calculate_gst([line(gst_rate=D("0")), line(unit_price=D("0.00"))], KERALA)
    assert result.tax_total == D("0.00")
    assert result.total == D("10000.00")


def test_result_values_are_decimals_and_result_is_immutable():
    result = calculate_gst([line()], KERALA)
    assert all(type(v) is D for v in amounts(result.lines[0]))
    with pytest.raises(AttributeError):
        result.total = D("1")


# Errors


@pytest.mark.parametrize(
    "field",
    ["unit_price", "quantity", "hsn_code", "code_type", "gst_rate", "price_includes_tax"],
)
def test_each_missing_field_is_named(field):
    missing = line()
    del missing[field]
    with pytest.raises(GstInputError, match=f"lines\\[0\\] is missing required field.*'{field}'"):
        calculate_gst([missing], KERALA)
    with pytest.raises(GstInputError, match=f"'{field}'"):
        calculate_gst([line(**{field: None})], KERALA)


def test_error_names_the_line_number():
    with pytest.raises(GstInputError, match=r"lines\[1\]"):
        calculate_gst([line(), line(quantity=0)], KERALA)


@pytest.mark.parametrize("field", ["unit_price", "quantity", "gst_rate"])
@pytest.mark.parametrize("value", [10.5, "10.50", True, D("NaN"), D("Infinity")])
def test_numbers_must_be_decimal_or_int(field, value):
    with pytest.raises(GstInputError, match=f"'{field}'"):
        calculate_gst([line(**{field: value})], KERALA)


@pytest.mark.parametrize("quantity", [0, D("0"), D("-1"), D("-0.001")])
def test_quantity_must_be_more_than_zero(quantity):
    with pytest.raises(GstInputError, match="'quantity' must be more than 0"):
        calculate_gst([line(quantity=quantity)], KERALA)


def test_quantity_with_more_than_3_decimal_places_is_rejected_not_rounded():
    with pytest.raises(GstInputError, match="'quantity' has more than 3 decimal places"):
        calculate_gst([line(quantity=D("1.0001"))], KERALA)
    # Trailing zeros are not extra precision.
    calculate_gst([line(quantity=D("1.5000"))], KERALA)


def test_unit_price_with_more_than_2_decimal_places_is_rejected_not_rounded():
    with pytest.raises(GstInputError, match="'unit_price' has more than 2 decimal places"):
        calculate_gst([line(unit_price=D("850.001"))], KERALA)
    calculate_gst([line(unit_price=D("850.000"))], KERALA)


def test_negative_unit_price_is_rejected():
    with pytest.raises(GstInputError, match="'unit_price' must not be negative"):
        calculate_gst([line(unit_price=D("-1.00"))], KERALA)


@pytest.mark.parametrize(
    "rate, message",
    [
        (D("-0.01"), "'gst_rate' must not be negative"),
        (D("100.01"), "'gst_rate' must not be more than 100"),
        (101, "'gst_rate' must not be more than 100"),
        (D("0.18"), "use 18, not 0.18"),
        (D("0.05"), "use 5, not 0.05"),
        (D("0.99"), "use 99, not 0.99"),
        (D("18.005"), "'gst_rate' has more than 2 decimal places"),
    ],
)
def test_invalid_gst_rate_is_rejected(rate, message):
    with pytest.raises(GstInputError, match=message):
        calculate_gst([line(gst_rate=rate)], KERALA)


@pytest.mark.parametrize("rate", [0, D("0.00"), 1, D("1.5"), D("18.000"), D("40"), 100])
def test_valid_gst_rates_are_accepted(rate):
    calculate_gst([line(gst_rate=rate)], KERALA)


@pytest.mark.parametrize(
    "hsn_code, code_type, message",
    [
        ("94036000", "goods", "'code_type' must be 'hsn' or 'sac'"),
        ("94036000", "HSN", "'code_type' must be 'hsn' or 'sac'"),
        ("940", "hsn", "4, 6 or 8 digits"),
        ("94036", "hsn", "4, 6 or 8 digits"),
        ("940360001", "hsn", "4, 6 or 8 digits"),
        ("9954", "hsn", "must not start with 99"),
        ("995469", "hsn", "must not start with 99"),
        ("99546912", "sac", "4 or 6 digits"),
        ("99546", "sac", "4 or 6 digits"),
        ("940360", "sac", "must start with 99"),
        ("9403 60", "hsn", "string of digits"),
        ("9403A0", "hsn", "string of digits"),
        ("９４０３", "hsn", "string of digits"),
        (94036000, "hsn", "string of digits"),
        ("", "hsn", "string of digits"),
    ],
)
def test_invalid_codes_are_rejected(hsn_code, code_type, message):
    with pytest.raises(GstInputError, match=message):
        calculate_gst([line(hsn_code=hsn_code, code_type=code_type)], KERALA)


@pytest.mark.parametrize(
    "hsn_code, code_type",
    [("9403", "hsn"), ("940360", "hsn"), ("94036000", "hsn"), ("9954", "sac"), ("995469", "sac")],
)
def test_valid_codes_are_accepted(hsn_code, code_type):
    calculate_gst([line(hsn_code=hsn_code, code_type=code_type)], KERALA)


@pytest.mark.parametrize("value", [1, 0, "True", "yes"])
def test_price_includes_tax_must_be_a_bool(value):
    with pytest.raises(GstInputError, match="'price_includes_tax' must be True or False"):
        calculate_gst([line(price_includes_tax=value)], KERALA)


@pytest.mark.parametrize("state", ["25", "28", "99", "97", "0", "320", 32, None, ""])
def test_unknown_place_of_supply_is_rejected(state):
    with pytest.raises(GstInputError, match="Unknown place of supply"):
        calculate_gst([line()], state)


@pytest.mark.parametrize("lines", [[], ()])
def test_empty_lines_are_rejected(lines):
    with pytest.raises(GstInputError, match="empty"):
        calculate_gst(lines, KERALA)


@pytest.mark.parametrize("lines", [line(), "lines", None, 5])
def test_lines_must_be_a_list(lines):
    with pytest.raises(GstInputError, match="must be a list"):
        calculate_gst(lines, KERALA)


def test_each_line_must_be_a_dict():
    with pytest.raises(GstInputError, match=r"lines\[0\] must be a dict"):
        calculate_gst([["10000.00", 1]], KERALA)


def test_invalid_seller_state_in_settings_is_a_configuration_error(settings):
    from django.core.exceptions import ImproperlyConfigured

    settings.SELLER_STATE_CODE = "28"
    with pytest.raises(ImproperlyConfigured, match="SELLER_STATE_CODE"):
        calculate_gst([line()], KERALA)
