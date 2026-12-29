"""Rupee formatting for templates.

    {% load money %}
    {{ product.price|inr }}          124999 -> ₹1,24,999, 1499.50 -> ₹1,499.50
    {{ mrp|saving:price|inr }}       the amount saved, or "" if there is no saving
    {{ mrp|percent_off:price }}      whole percent off, rounded down: 15 for 39999 -> 33999

No prior price or discount shows while prior_price_shown() is False: saving and percent_off
then give "", so no page, filter or script can show one.

Display only: these filters never calculate a price or tax (PRD section 3, rules 2 and 3).
Floats are rejected, as in core.tax, because they cannot hold paise exactly.
"""

from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, InvalidOperation

from django import template
from django.conf import settings

register = template.Library()

PAISE = Decimal("0.01")
RUPEE = "\u20b9"
MINUS = "\u2212"


def to_decimal(value) -> Decimal | None:
    """Decimal, int or numeric string to Decimal. None and "" give None. Floats raise."""
    if value is None or value == "":
        return None
    if isinstance(value, bool) or isinstance(value, float):
        raise TypeError(f"Money must be a Decimal, int or string, not {type(value).__name__}.")
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, int):
        result = Decimal(value)
    elif isinstance(value, str):
        try:
            result = Decimal(value.strip())
        except InvalidOperation:
            raise ValueError(f"Not an amount: {value!r}") from None
    else:
        raise TypeError(f"Money must be a Decimal, int or string, not {type(value).__name__}.")
    if not result.is_finite():
        raise ValueError(f"Not an amount: {value!r}")
    return result


def group_indian(digits: str) -> str:
    """'12500000' -> '1,25,00,000': the last three digits, then groups of two."""
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    groups.insert(0, head)
    return ",".join(groups) + "," + tail


@register.filter
def inr(value) -> str:
    """Format an amount as Indian rupees. Paise show only when they are not zero."""
    amount = to_decimal(value)
    if amount is None:
        return ""
    amount = amount.quantize(PAISE, rounding=ROUND_HALF_UP)
    sign = MINUS if amount < 0 else ""
    rupees, paise = f"{abs(amount):.2f}".split(".")
    text = RUPEE + group_indian(rupees)
    if paise != "00":
        text += "." + paise
    return sign + text


def prior_price_shown() -> bool:
    """Whether a struck-through price, "N% off" and the Discount filter may show.

    Only with sample content, never on production, until QNC's lawyer confirms the prior-price
    rule (E-Commerce Rules, rule 4(13)) and S2 records real prior prices (docs/DATA_MODEL.md,
    "Prior price and price history"). This is the only place to change then."""
    return bool(getattr(settings, "SHOW_SAMPLE_CONTENT", False))


@register.filter
def saving(mrp, price) -> Decimal | str:
    """mrp minus price when the MRP is higher, otherwise "" (so the template shows nothing).
    Always "" while prior_price_shown() is False."""
    if not prior_price_shown():
        return ""
    mrp, price = to_decimal(mrp), to_decimal(price)
    if mrp is None or price is None or mrp <= price:
        return ""
    return mrp - price


@register.filter
def percent_off(mrp, price) -> int | str:
    """The saving as a whole percent of the MRP, rounded down so it never overstates the
    discount. "" when there is no saving, or when it is under 1%."""
    amount = saving(mrp, price)
    if amount == "":
        return ""
    percent = int((amount * 100 / to_decimal(mrp)).to_integral_value(rounding=ROUND_DOWN))
    return percent or ""
