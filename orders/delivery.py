"""Delivery charges (PRD CHK-06, CHK-07 and D3; docs/DATA_MODEL.md, "DeliveryRule" and
"Delivery GST (placeholder)").

delivery_quote() is the only place that decides a delivery charge, and delivery_tax_line() the
only place that decides how that charge is taxed. Checkout, the order summary and the sample
orders all call them; nothing else works out delivery.

S1: while SHOW_SAMPLE_CONTENT is True the charge is a sample (₹1,500 an order, marked "Sample"),
and two states are sample "not served" states so the refusal (CHK-07) can be reviewed. With it
False, delivery_quote() raises DeliveryNotSetUp and checkout asks the customer to contact us.
S3: delivery_quote() reads orders.models.DeliveryRule (state_code, is_served, charge,
free_above), as DATA_MODEL.md describes; its callers do not change.

No delivery dates are promised anywhere: made-to-order items get "We'll confirm the delivery
date after your order."
"""

from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings

from core.states import is_valid_state_code
from core.tax import state_name

SAMPLE_CHARGE = Decimal("1500")
# Sample "not served" states, so checkout's refusal can be reviewed (sample mode only).
SAMPLE_NOT_SERVED = {code: state_name(code) for code in ("31", "35")}

NOT_SET_UP = "Delivery charges are not set up yet."
CONTACT_US = "Please contact us to complete this order."
NOT_SERVED = "We don't deliver to this state yet. Please contact us."
MADE_TO_ORDER = "We'll confirm the delivery date after your order."


class DeliveryNotSetUp(Exception):
    """No delivery rules yet (outside sample mode, until S3)."""


@dataclass(frozen=True)
class Quote:
    served: bool
    charge: Decimal  # including GST, like the store's prices (PRD D1)
    sample: bool
    made_to_order: bool  # any line is made to order: no date until after the order
    message: str = ""  # why a state is not served


def delivery_quote(lines, address) -> Quote:
    """The delivery charge for these cart lines (cart.session_cart.Line) to this address (a
    dict with "state_code"). The only place that decides delivery charges."""
    state = (address or {}).get("state_code")
    if not is_valid_state_code(state):
        raise ValueError(f"Unknown delivery state code {state!r}.")
    made_to_order = any(line.variant.made_to_order for line in lines)
    if not getattr(settings, "SHOW_SAMPLE_CONTENT", False):
        # S3: orders.models.DeliveryRule for this state (or the "all other states" row).
        raise DeliveryNotSetUp(NOT_SET_UP)
    if state in SAMPLE_NOT_SERVED:
        return Quote(False, Decimal(0), True, made_to_order, NOT_SERVED)
    return Quote(True, SAMPLE_CHARGE, True, made_to_order)


def usual_charge() -> Quote | None:
    """The delivery charge to show before the customer gives an address, on the product page and
    in the cart, or None: "Delivery is worked out at checkout". Only a charge that is the same
    for every order may be given here, so checkout never adds a surprise.
    S3: the charge when every served state has the same one and no free_above, else None."""
    if not getattr(settings, "SHOW_SAMPLE_CONTENT", False):
        return None
    return Quote(True, SAMPLE_CHARGE, True, False)


def delivery_tax_line(charge, product_tax_lines) -> dict | None:
    """The delivery charge as its own core.tax.calculate_gst line (CHK-06), or None for no
    charge.

    PLACEHOLDER UNTIL THE CLIENT'S CA CONFIRMS (docs/DATA_MODEL.md, "Delivery GST
    (placeholder)"): delivery is treated as part of a composite supply with the goods, so it is
    taxed at the highest GST rate among the cart's lines, with that line's HSN code (the first
    such line when several share the highest rate). The charge includes GST, like the prices.
    This function is the only place to change when the CA decides."""
    charge = Decimal(charge or 0)
    if charge <= 0:
        return None
    if not product_tax_lines:
        raise ValueError("A delivery charge needs at least one product line.")
    top = max(product_tax_lines, key=lambda line: Decimal(line["gst_rate"]))
    return {
        "unit_price": charge,
        "quantity": 1,
        "hsn_code": top["hsn_code"],
        "code_type": top["code_type"],
        "gst_rate": top["gst_rate"],
        "price_includes_tax": True,
    }
