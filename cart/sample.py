"""Sample-only data for the S1 cart page (docs/DESIGN.md, "Cart"). Used only while
SHOW_SAMPLE_CONTENT is True, and never on production.

The sample products' placeholder HSN codes and GST rates are in catalog.sample (sample_tax).
"""

# The cart a visitor sees the first time they open /cart/ in a session (while
# SHOW_SAMPLE_CONTENT is True and their cart is still empty): (product slug, variant code,
# quantity). The variant code is the end of the SKU, such as "183" in STL-0017-183.
SAMPLE_CART = [
    ("two-door-steel-almirah-with-locker", "183", 1),
    ("teak-wood-dining-chairs", "4", 1),
    ("three-seater-fabric-sofa-cream", "STD", 1),
    ("four-seater-wooden-dining-set", "STD", 2),
]

# Sample coupon codes (a change request, pending client confirmation: PRD section 2). The real
# coupon model, admin and limits come in S3. While SHOW_SAMPLE_CONTENT is False there are none.
# percent: a share of the subtotal, rounded down to whole rupees; amount: whole rupees off.
# minimum: the subtotal (GST included, before the discount) the order must reach.
SAMPLE_COUPONS = {
    "SAMPLE10": {"percent": 10, "amount": 0, "minimum": 20000},
    "SAMPLE500": {"percent": 0, "amount": 500, "minimum": 0},
}
