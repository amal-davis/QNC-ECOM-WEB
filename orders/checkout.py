"""The S1 checkout's state, kept in the session next to the cart (no models until S3;
docs/DESIGN.md §8.9).

request.session["checkout"] holds what each step saved, never money:
  {"contact": {"phone"}, "address": {AddressForm fields}, "delivery": True,
   "billing": {"same": bool, "address": {...} or None, "gstin", "company_name"},
   "agreed": True (the terms box, until the payment), "failed": True (after a failed
   payment), "method": the way to pay chosen then (sample payment only), "cart": the cart's
   fingerprint when the delivery step was confirmed}

Every amount is worked out again on each request: the coupon split by cart.coupons (through
cart.views.summary), the delivery charge by orders.delivery.delivery_quote, its tax line by
orders.delivery.delivery_tax_line, and the GST by core.tax.calculate_gst with the delivery state
as the place of supply (CHK-05). Changing the cart sends the customer back to the delivery
step; changing the address too.
"""

import json
from dataclasses import dataclass, field

from django.conf import settings

from cart import session_cart
from cart.views import cart_state, summary
from orders.delivery import DeliveryNotSetUp, delivery_quote, delivery_tax_line

SESSION_KEY = "checkout"
STEPS = ["contact", "address", "delivery", "billing", "review"]
TITLES = {
    "contact": "Contact",
    "address": "Delivery address",
    "delivery": "Delivery",
    "billing": "Billing",
    "review": "Review and pay",
}
BUTTONS = {
    "contact": "Continue to delivery address",
    "address": "Continue to delivery",
    "delivery": "Continue to billing",
    "billing": "Continue to review",
}


def data(session) -> dict:
    value = session.get(SESSION_KEY)
    return value if isinstance(value, dict) else {}


def save(session, value: dict) -> None:
    session[SESSION_KEY] = value


def clear(session) -> None:
    session.pop(SESSION_KEY, None)


def fingerprint(lines, code) -> str:
    return json.dumps([[line.variant.sku, line.quantity] for line in lines] + [code])


@dataclass
class State:
    lines: list
    numbers: dict
    saved: dict
    quote: object = None  # orders.delivery.Quote, once the address is known
    quote_error: str = ""  # delivery charges not set up (outside sample mode)
    dropped: str = ""  # a coupon taken off because the cart no longer qualifies
    done: dict = field(default_factory=dict)
    open: str = "contact"

    @property
    def address(self):
        return self.saved.get("address")

    @property
    def ready_to_pay(self) -> bool:
        return all(self.done[step] for step in STEPS[:-1])


def numbers_for(lines, code, address):
    """(summary, quote, quote_error) for these lines to this address (None: not chosen yet,
    so GST is shown for the seller's state, as in the cart)."""
    quote, quote_error, extra = None, "", []
    if address and lines:
        try:
            quote = delivery_quote(lines, address)
        except DeliveryNotSetUp as problem:
            quote_error = str(problem)
        if quote and quote.served:
            tax_lines = [session_cart.tax_line(line) for line in lines]
            delivery = delivery_tax_line(quote.charge, tax_lines)
            extra = [delivery] if delivery else []
    state = address["state_code"] if address else settings.SELLER_STATE_CODE
    numbers = summary(lines, code, state=state, extra=extra)
    numbers["delivery"] = numbers["extra"][0] if extra else None
    numbers["delivery_sample"] = bool(quote and quote.sample)
    numbers["has_address"] = bool(address)
    return numbers, quote, quote_error


def current(session, edit="") -> State:
    """The checkout as it stands: the cart (with its coupon checked again), the saved steps,
    which steps are done, and which one is open (the first not done, or `edit` if it can be
    reached)."""
    cart = cart_state(session)
    lines = cart["lines"]
    code = session_cart.coupon(session)
    saved = data(session)
    stamp = fingerprint(lines, code)
    if saved.get("cart") != stamp:
        # The cart changed since delivery was confirmed: confirm it (and the terms) again.
        saved.pop("delivery", None)
        saved.pop("agreed", None)
        saved["cart"] = stamp
        save(session, saved)
    numbers, quote, quote_error = numbers_for(lines, code, saved.get("address"))
    state = State(lines, numbers, saved, quote, quote_error, cart["dropped"])
    previous = True
    for step in STEPS:
        if step == "review":
            here = False
        elif step == "delivery":
            here = bool(saved.get("delivery") and quote and quote.served)
        else:
            here = bool(saved.get(step))
        state.done[step] = previous and here
        previous = state.done[step]
    reachable = [
        step for index, step in enumerate(STEPS) if all(state.done[s] for s in STEPS[:index])
    ]
    first_open = next(step for step in STEPS if not state.done[step])
    state.open = edit if edit in reachable else first_open
    return state
