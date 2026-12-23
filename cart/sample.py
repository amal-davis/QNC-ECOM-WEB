"""Sample-only data for the S1 cart page (docs/DESIGN.md, "Cart"). Used only while
SHOW_SAMPLE_CONTENT is True, and never on production.

SAMPLE PLACEHOLDERS, NOT TAX ADVICE: the HSN codes and GST rates below only let the cart page
show "Includes GST of ₹x" from core.tax.calculate_gst with the sample catalogue. Real HSN codes
and rates come only from the client's CA (PRD D8), on each product, in S2.
"""

from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

# The cart a visitor sees the first time they open /cart/ in a session (while
# SHOW_SAMPLE_CONTENT is True and their cart is still empty): (product slug, variant code,
# quantity). The variant code is the end of the SKU, such as "183" in STL-0017-183.
SAMPLE_CART = [
    ("two-door-steel-almirah-with-locker", "183", 1),
    ("teak-wood-dining-chairs", "4", 1),
    ("three-seater-fabric-sofa-cream", "STD", 1),
    ("four-seater-wooden-dining-set", "STD", 2),
]

# Sample placeholders (see the module docstring): seating 9401, lamps and lighting 9405,
# everything else 9403, all at 18%.
SEATING = {("wooden", "dining-chairs")}  # and every sofa
LIGHTING = {"floor-lamps", "table-lamps", "pendant-lamps"}
SAMPLE_RATE = Decimal("18")


def sample_tax(product) -> tuple[str, str, Decimal]:
    """(hsn_code, code_type, gst_rate) for a sample product: placeholders, sample mode only."""
    if not getattr(settings, "SHOW_SAMPLE_CONTENT", False):
        raise ImproperlyConfigured(
            "Sample HSN codes are for SHOW_SAMPLE_CONTENT only. Real codes come from the CA."
        )
    if product.category == "sofas" or (product.category, product.sub) in SEATING:
        return "9401", "hsn", SAMPLE_RATE
    if product.sub in LIGHTING:
        return "9405", "hsn", SAMPLE_RATE
    return "9403", "hsn", SAMPLE_RATE


# Sample coupon codes (a change request, pending client confirmation: PRD section 2). The real
# coupon model, admin and limits come in S3. While SHOW_SAMPLE_CONTENT is False there are none.
# percent: a share of the subtotal, rounded down to whole rupees; amount: whole rupees off.
# minimum: the subtotal (GST included, before the discount) the order must reach.
SAMPLE_COUPONS = {
    "SAMPLE10": {"percent": 10, "amount": 0, "minimum": 20000},
    "SAMPLE500": {"percent": 0, "amount": 500, "minimum": 0},
}
