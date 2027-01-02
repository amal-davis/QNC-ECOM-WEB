"""Coupon codes on the S1 cart (docs/DESIGN.md §8.7; docs/DATA_MODEL.md, "Coupon allocation",
an S3 addition). Sample codes only (cart.sample.SAMPLE_COUPONS), while SHOW_SAMPLE_CONTENT is
True. This module is the only place that works out a coupon's discount and splits it across
the lines; core.tax.calculate_gst then works out the GST on what is left.

The rule:
- A percentage coupon takes that share of the subtotal, rounded DOWN to whole rupees. A
  fixed-amount coupon takes its whole-rupee amount, never more than the subtotal (rounded down).
- A coupon is a discount on the bill, so it lowers the taxable value. The discount is split
  across the lines in paise, in proportion to their line totals: each share is rounded down,
  and the paise left over go to the largest line (the next largest if it has no room). No line
  goes below 0, and the shares add up exactly to the discount.
- Each discounted line goes to calculate_gst as one amount: unit_price = the line total less
  its share, quantity 1, price_includes_tax True (a discounted amount often cannot be split
  evenly per unit to the paisa). That is only how the tax is worked out; an S3 order line
  stores the quantity, unit price, discount share and taxable value separately.
"""

from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings

from cart.sample import SAMPLE_COUPONS
from core.templatetags.money import inr


@dataclass
class Check:
    ok: bool
    message: str
    discount: Decimal = Decimal(0)  # whole rupees


def normalise(code) -> str:
    return str(code or "").strip().upper()


def enabled() -> bool:
    """There are only sample codes until S3."""
    return settings.SHOW_SAMPLE_CONTENT


def find(code):
    """The sample coupon for a code (any case, spaces trimmed), or None."""
    if not enabled():
        return None
    return SAMPLE_COUPONS.get(normalise(code))


def discount(coupon, subtotal) -> Decimal:
    """The discount in whole rupees for this subtotal (GST included, before the discount)."""
    whole = int(Decimal(subtotal))  # rounded down: subtotals are never negative
    if coupon["percent"]:
        return Decimal(whole * coupon["percent"] // 100)
    return Decimal(min(coupon["amount"], whole))


def minimum_message(code, coupon) -> str:
    return f"{normalise(code)} needs an order of {inr(coupon['minimum'])} or more."


def check(code, subtotal) -> Check:
    """Whether a code can be used on this subtotal, and its discount."""
    coupon = find(code)
    if coupon is None:
        return Check(False, "This code isn't valid.")
    if Decimal(subtotal) < coupon["minimum"]:
        return Check(False, minimum_message(code, coupon))
    return Check(True, "", discount(coupon, subtotal))


def allocate(discount_paise: int, line_paise: list[int]) -> list[int]:
    """Splits a discount (paise) across lines (their totals in paise): each share in
    proportion, rounded down, the leftover paise to the largest line first. No share is more
    than its line, and the shares add up to the discount (which must not exceed the total)."""
    total = sum(line_paise)
    if discount_paise < 0 or discount_paise > total:
        raise ValueError("The discount must be from 0 to the lines' total.")
    if discount_paise == 0:
        return [0] * len(line_paise)
    shares = [discount_paise * amount // total for amount in line_paise]
    left = discount_paise - sum(shares)
    # Largest line first; the first of equal lines.
    for index in sorted(range(len(line_paise)), key=lambda i: (-line_paise[i], i)):
        if left == 0:
            break
        room = line_paise[index] - shares[index]
        take = min(room, left)
        shares[index] += take
        left -= take
    return shares
