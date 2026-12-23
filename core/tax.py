"""GST calculation, and the names of the GST states. The only place in the project that does GST
maths (PRD section 3, rule 2).

Rules and rounding: DATA_MODEL.md section 2. Contract: INTEGRATION.md section 5, C1 and C2.

calculate_gst() makes no database queries. It reads only its arguments and
settings.SELLER_STATE_CODE.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import (
    ROUND_HALF_UP,
    Context,
    Decimal,
    DivisionByZero,
    InvalidOperation,
    Overflow,
    localcontext,
)

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import models

from core.states import STATES, is_valid_state_code

PAISA = Decimal("0.01")
ZERO = Decimal("0.00")
QUANTITY_PLACES = Decimal("0.001")
DECIMAL_CONTEXT = Context(
    prec=50, rounding=ROUND_HALF_UP, traps=[InvalidOperation, DivisionByZero, Overflow]
)

REQUIRED_FIELDS = (
    "unit_price",
    "quantity",
    "hsn_code",
    "code_type",
    "gst_rate",
    "price_includes_tax",
)


class CodeType(models.TextChoices):
    HSN = "hsn", "HSN (goods)"
    SAC = "sac", "SAC (services)"


class GstInputError(ValueError):
    """An input to calculate_gst is missing or invalid. The message names the line and field."""


@dataclass(frozen=True)
class GstLine:
    taxable_value: Decimal
    cgst: Decimal
    sgst: Decimal
    igst: Decimal
    line_total: Decimal


@dataclass(frozen=True)
class GstResult:
    lines: tuple[GstLine, ...]
    taxable_total: Decimal
    cgst_total: Decimal
    sgst_total: Decimal
    igst_total: Decimal
    tax_total: Decimal
    total: Decimal


def code_error(code, code_type) -> str | None:
    """Return why an HSN or SAC code is invalid, or None if it is valid.

    HSN: 4, 6 or 8 digits, not starting with 99. SAC: 4 or 6 digits, starting with 99.
    Also used to check SiteSettings.delivery_hsn_code.
    """
    if code_type not in CodeType.values:
        return "'code_type' must be 'hsn' or 'sac'"
    if not isinstance(code, str) or not code.isascii() or not code.isdigit():
        return "'hsn_code' must be a string of digits"
    if code_type == CodeType.HSN:
        if len(code) not in (4, 6, 8):
            return "an HSN code must have 4, 6 or 8 digits"
        if code.startswith("99"):
            return "an HSN code must not start with 99 (that is a SAC code)"
    else:
        if len(code) not in (4, 6):
            return "a SAC code must have 4 or 6 digits"
        if not code.startswith("99"):
            return "a SAC code must start with 99"
    return None


def gst_rate_error(rate: Decimal) -> str | None:
    """Return why a GST rate is invalid, or None if it is valid.

    The rate is a percentage: 0, or from 1 to 100, with at most 2 decimal places.
    Also used to check SiteSettings.delivery_gst_rate.
    """
    if rate < 0:
        return "'gst_rate' must not be negative"
    if rate > 100:
        return "'gst_rate' must not be more than 100. It is a percentage"
    if 0 < rate < 1:
        return f"'gst_rate' is a percentage: use {(rate * 100).normalize():f}, not {rate}"
    if rate != rate.quantize(PAISA):
        return "'gst_rate' has more than 2 decimal places"
    return None


def state_name(code: str) -> str:
    """The state or union territory for a GST state code: "32" is "Kerala". Raises ValueError for
    an unknown code. The names are core.states.STATES. Used by checkout, and by the planner
    (INTEGRATION.md section 12)."""
    if not is_valid_state_code(code):
        raise ValueError(
            f"Unknown state code {code!r}. Use a two-digit string from core.states, such as '32'."
        )
    return STATES[code]


def calculate_gst(lines, place_of_supply_state_code) -> GstResult:
    seller_state_code = settings.SELLER_STATE_CODE
    if not is_valid_state_code(seller_state_code):
        raise ImproperlyConfigured(
            f"SELLER_STATE_CODE {seller_state_code!r} is not a current GST state code."
        )
    if not is_valid_state_code(place_of_supply_state_code):
        raise GstInputError(
            f"Unknown place of supply state code {place_of_supply_state_code!r}. "
            "Use a two-digit string from core.states, such as '32'."
        )
    if isinstance(lines, str | bytes | Mapping) or not isinstance(lines, Sequence):
        raise GstInputError("'lines' must be a list of line dicts.")
    if not lines:
        raise GstInputError("'lines' is empty. Pass at least one line.")

    same_state = place_of_supply_state_code == seller_state_code

    # A fresh context, not a copy of the caller's, so the caller's precision, rounding and traps
    # can't change any step, including the totals.
    with localcontext(DECIMAL_CONTEXT):
        results = tuple(
            _calculate_line(_check_line(index, line), same_state)
            for index, line in enumerate(lines)
        )
        taxable_total = sum((line.taxable_value for line in results), ZERO)
        cgst_total = sum((line.cgst for line in results), ZERO)
        sgst_total = sum((line.sgst for line in results), ZERO)
        igst_total = sum((line.igst for line in results), ZERO)
        return GstResult(
            lines=results,
            taxable_total=taxable_total,
            cgst_total=cgst_total,
            sgst_total=sgst_total,
            igst_total=igst_total,
            tax_total=cgst_total + sgst_total + igst_total,
            total=sum((line.line_total for line in results), ZERO),
        )


def _round(value: Decimal) -> Decimal:
    """Round to the paisa, half up."""
    return value.quantize(PAISA, rounding=ROUND_HALF_UP)


def _calculate_line(line: dict, same_state: bool) -> GstLine:
    rate = line["gst_rate"]
    gross = _round(line["unit_price"] * line["quantity"])

    if line["price_includes_tax"]:
        if same_state:
            cgst = sgst = _round(gross * rate / (2 * (100 + rate)))
            igst = ZERO
        else:
            cgst = sgst = ZERO
            igst = _round(gross * rate / (100 + rate))
        taxable = gross - cgst - sgst - igst
    else:
        if same_state:
            cgst = sgst = _round(gross * rate / 200)
            igst = ZERO
        else:
            cgst = sgst = ZERO
            igst = _round(gross * rate / 100)
        taxable = gross

    return GstLine(
        taxable_value=taxable,
        cgst=cgst,
        sgst=sgst,
        igst=igst,
        line_total=taxable + cgst + sgst + igst,
    )


def _check_line(index: int, line) -> dict:
    """Check one input line and return the fields calculate_gst uses. Extra keys are ignored."""
    where = f"lines[{index}]"
    if not isinstance(line, Mapping):
        raise GstInputError(f"{where} must be a dict, not {type(line).__name__}.")

    missing = [name for name in REQUIRED_FIELDS if line.get(name) is None]
    if missing:
        names = ", ".join(f"'{name}'" for name in missing)
        raise GstInputError(f"{where} is missing required field(s): {names}.")

    unit_price = _number(where, "unit_price", line["unit_price"])
    if unit_price < 0:
        raise GstInputError(f"{where}: 'unit_price' must not be negative.")
    if unit_price != unit_price.quantize(PAISA):
        raise GstInputError(f"{where}: 'unit_price' has more than 2 decimal places.")

    quantity = _number(where, "quantity", line["quantity"])
    if quantity <= 0:
        raise GstInputError(f"{where}: 'quantity' must be more than 0.")
    if quantity != quantity.quantize(QUANTITY_PLACES):
        raise GstInputError(f"{where}: 'quantity' has more than 3 decimal places.")

    gst_rate = _number(where, "gst_rate", line["gst_rate"])
    problem = gst_rate_error(gst_rate)
    if problem:
        raise GstInputError(f"{where}: {problem}.")

    problem = code_error(line["hsn_code"], line["code_type"])
    if problem:
        raise GstInputError(
            f"{where}: {problem} (got hsn_code={line['hsn_code']!r}, "
            f"code_type={line['code_type']!r})."
        )

    includes_tax = line["price_includes_tax"]
    if not isinstance(includes_tax, bool):
        raise GstInputError(f"{where}: 'price_includes_tax' must be True or False.")

    return {
        "unit_price": unit_price,
        "quantity": quantity,
        "gst_rate": gst_rate,
        "price_includes_tax": includes_tax,
    }


def _number(where: str, name: str, value) -> Decimal:
    """Accept Decimal or int. Reject float, bool, str and NaN or infinity."""
    if isinstance(value, bool) or not isinstance(value, Decimal | int):
        raise GstInputError(
            f"{where}: '{name}' must be a Decimal or int, not {type(value).__name__}."
        )
    value = Decimal(value)
    if not value.is_finite():
        raise GstInputError(f"{where}: '{name}' must be a finite number.")
    return value
