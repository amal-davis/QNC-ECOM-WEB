"""Sample orders for S1 review (docs/DESIGN.md §8.10 and §8.11). Sample mode only: nothing
here runs with SHOW_SAMPLE_CONTENT False, and no real order, payment or email is made.

- Orders placed through the sample checkout are kept in the visitor's session
  (request.session["sample_orders"], by UUID; the newest 20).
- Three fixed sample orders, in different statuses, can be tracked from any browser; /ui/
  lists their numbers and phones. They belong to invented customers, so they are in nobody's
  order history.
- Every signed-in user has 24 sample orders of their own for the order history page
  (HISTORY), in every status. Only that user's history, links and tracking find them.

Numbers look like real ones (core.numbering's format and financial year) with "SAMPLE-" in
front, such as SAMPLE-ORD/26-27/00001, so they can never clash with real numbers. They are
counted in Redis, never in core.models.NumberSequence. The fixed samples use 09001 to 09003
and the order history's 08001 to 08024, which the counter skips.

An order here is a plain dict that the session can store (amounts as strings). S3 replaces it
with orders.models.Order; the pages read the same keys.
"""

import re
import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from accounts.forms import normalise_phone
from cart import session_cart
from core.numbering import financial_year, india_date
from core.tax import calculate_gst
from orders.checkout import numbers_for

SESSION_KEY = "sample_orders"
KEEP = 20
PREFIX = "SAMPLE-ORD"
FIXED_VALUES = {9001, 9002, 9003, *range(8001, 8025)}
INDIA = ZoneInfo("Asia/Kolkata")
# The sample payment page's tiles, and "Paid by UPI (sample)" on the confirmation.
METHODS = {
    "upi": "UPI",
    "card": "Debit or credit card",
    "netbanking": "Netbanking",
    "wallet": "Wallet",
}
MONEY = (
    "subtotal",
    "discount",
    "delivery",
    "taxable",
    "cgst",
    "sgst",
    "igst",
    "total",
    "gst_total",
)


def enabled() -> bool:
    return bool(getattr(settings, "SHOW_SAMPLE_CONTENT", False))


def normalise_number(value) -> str:
    """An order number as typed: spaces taken out, capitals."""
    return re.sub(r"\s+", "", str(value or "")).upper()


def next_number(now=None) -> str:
    """The next sample number for this financial year, counted in the cache."""
    year = financial_year(india_date(now or timezone.now()))
    key = f"orders:sample-number:{year}"
    cache.add(key, 0, timeout=None)
    value = cache.incr(key)
    while value in FIXED_VALUES:
        value = cache.incr(key)
    return f"{PREFIX}/{year}/{value:05d}"


def _money(numbers: dict) -> dict:
    return {key: str(numbers[key]) if numbers.get(key) is not None else None for key in MONEY}


def build_order(
    lines,
    code,
    *,
    contact,
    shipping,
    billing,
    gstin="",
    company_name="",
    number,
    placed_at,
    status="confirmed",
    events=None,
    courier="",
    tracking_number="",
    order_uuid=None,
) -> dict:
    """An order dict from cart lines: each line total from calculate_gst, and the summary
    (coupon, delivery and GST for the delivery state) from orders.checkout.numbers_for."""
    numbers, quote, _error = numbers_for(lines, code, shipping)
    items = []
    for line in lines:
        gst = calculate_gst([session_cart.tax_line(line)], shipping["state_code"]).lines[0]
        items.append(
            {"sku": line.variant.sku, "quantity": line.quantity, "line_total": str(gst.line_total)}
        )
    return {
        "uuid": str(order_uuid or uuid.uuid4()),
        "number": number,
        "placed_at": placed_at.isoformat(),
        "status": status,
        "events": events
        if events is not None
        else [{"status": "confirmed", "at": placed_at.isoformat()}],
        "made_to_order": any(line.variant.made_to_order for line in lines),
        "first_name": contact["name"].split()[0] if contact["name"] else "",
        "name": contact["name"],
        "email": contact["email"],
        "phone": contact["phone"],
        "items": items,
        "shipping": shipping,
        "billing": billing,
        "gstin": gstin,
        "company_name": company_name,
        "coupon": numbers["coupon"],
        "item_count": numbers["item_count"],
        "state": numbers["state"],
        "delivery_sample": numbers["delivery_sample"],
        "numbers": _money(numbers),
        "courier": courier,
        "tracking_number": tracking_number,
        "sample": True,
    }


def place(request, state, method="") -> dict:
    """A paid sample order from the checkout (orders.checkout.State), kept in the session.
    method is a key of METHODS, or "" when none was sent."""
    saved = state.saved
    billing = saved["billing"]
    user = request.user
    order = build_order(
        state.lines,
        state.numbers["coupon"],
        contact={
            "name": user.first_name or saved["address"]["name"],
            "email": user.email,
            "phone": saved["contact"]["phone"],
        },
        shipping=saved["address"],
        billing=None if billing["same"] else billing["address"],
        gstin=billing.get("gstin", ""),
        company_name=billing.get("company_name", ""),
        number=next_number(),
        placed_at=timezone.now(),
    )
    order["method"] = method
    order["user_id"] = user.pk
    orders = request.session.get(SESSION_KEY) or {}
    orders[order["uuid"]] = order
    request.session[SESSION_KEY] = dict(list(orders.items())[-KEEP:])
    return order


def products(skus) -> dict[str, tuple]:
    """{sku: (page, variant, its address)} for the items of orders, in one go. Where the shop has
    the real products, an order placed from the cart has real ones, and the fixed sample orders
    still have samples: those have no product page to link to, so their address is blank."""
    from catalog import sample
    from catalog.listing import get_shop

    def url(page):
        return sample.product_url(page.product.slug)

    found = {}
    if settings.CATALOGUE_SOURCE == "database":
        for sku, (page, variant) in get_shop().variants(skus).items():
            found[sku] = (page, variant, url(page))
    for sku, (page, variant) in sample.variants_by_sku(skus).items():
        link = url(page) if settings.CATALOGUE_SOURCE == "sample" else ""
        found.setdefault(sku, (page, variant, link))
    return found


# ---------- The three fixed sample orders ----------


def _line(slug, code, quantity, products=None):
    from catalog import sample

    page = sample.product_page(slug, products)
    variant = next(v for v in page.variants if v.sku.endswith(f"-{code}"))
    return session_cart.Line(page, variant, quantity)


def _at(day, hour=11):
    return datetime(2026, *day, hour, 0, tzinfo=INDIA)


def _events(*pairs):
    return [{"status": status, "at": _at(day).isoformat()} for status, day in pairs]


def _address(name, phone, line1, line2, city, pincode, state_code, landmark=""):
    return {
        "name": name,
        "phone": phone,
        "pincode": pincode,
        "line1": line1,
        "line2": line2,
        "landmark": landmark,
        "city": city,
        "state_code": state_code,
    }


FIXED = [
    {
        "key": "in-production",
        "contact": {"name": "Asha Menon", "email": "asha@example.com", "phone": "+919876543210"},
        "address": (
            "Asha Menon",
            "+919876543210",
            "12/406, Sree Nilayam",
            "Kaloor Kadavanthra Road",
            "Kochi",
            "682017",
            "32",
            "Opposite the public library",
        ),
        "lines": [("l-shaped-fabric-sofa-beige", "STD", 1), ("teak-wood-dining-chairs", "4", 1)],
        "status": "processing",
        "events": (("confirmed", (12, 10)), ("processing", (12, 12))),
        "placed": (12, 10),
    },
    {
        "key": "dispatched",
        "contact": {"name": "Rahul Nair", "email": "rahul@example.com", "phone": "+919812345678"},
        "address": (
            "Rahul Nair",
            "+919812345678",
            "Flat 3B, Lakeview Apartments",
            "4th Cross, Indiranagar",
            "Bengaluru",
            "560038",
            "29",
        ),
        "lines": [("two-door-steel-almirah-with-locker", "183", 1)],
        "status": "dispatched",
        "events": (("confirmed", (12, 5)), ("processing", (12, 6)), ("dispatched", (12, 9))),
        "placed": (12, 5),
        "courier": "Sample Courier",
        "tracking_number": "SMPL1234567890",
    },
    {
        "key": "delivered",
        "contact": {"name": "Divya Raj", "email": "divya@example.com", "phone": "+919900112233"},
        "address": (
            "Divya Raj",
            "+919900112233",
            "No. 8, Gandhi Street",
            "T. Nagar",
            "Chennai",
            "600017",
            "33",
        ),
        "lines": [("four-seater-wooden-dining-set", "STD", 1)],
        "status": "delivered",
        "events": (
            ("confirmed", (11, 20)),
            ("processing", (11, 21)),
            ("dispatched", (11, 24)),
            ("delivered", (11, 28)),
        ),
        "placed": (11, 20),
        "courier": "Sample Courier",
        "tracking_number": "SMPL9876543210",
    },
]


def fixed_orders() -> list[dict]:
    """The three fixed sample orders (sample mode only), with fixed UUIDs and numbers."""
    if not enabled():
        return []
    orders = []
    for index, spec in enumerate(FIXED, start=1):
        placed = _at(spec["placed"], 10)
        orders.append(
            build_order(
                [_line(*line) for line in spec["lines"]],
                "",
                contact=spec["contact"],
                shipping=_address(*spec["address"]),
                billing=None,
                number=f"{PREFIX}/{financial_year(india_date(placed))}/{9000 + index:05d}",
                placed_at=placed,
                status=spec["status"],
                events=_events(*spec["events"]),
                courier=spec.get("courier", ""),
                tracking_number=spec.get("tracking_number", ""),
                order_uuid=uuid.uuid5(uuid.NAMESPACE_URL, f"qnc-sample-order-{spec['key']}"),
            )
        )
    return orders


# ---------- The signed-in user's sample orders, for the order history page ----------

LOCKER = ("three-door-steel-almirah-with-panelled-doors-grey-with-locker", "STD", 1)
COT = ("single-steel-cot-with-rail-headboard-black-heavy-duty", "STD", 2)
CABINET = ("four-drawer-filing-cabinet-grey-with-central-lock", "STD", 1)
BOOKCASE = ("five-shelf-bookcase-teak-and-brass-90-cm-wide", "STD", 2)
L_SOFA = ("l-shaped-fabric-sofa-beige", "STD", 1)  # made to order
DINING = ("four-seater-wooden-dining-set", "STD", 1)  # made to order
WARDROBE = ("three-door-wardrobe-walnut", "STD", 1)  # made to order
SOFA = ("three-seater-fabric-sofa-grey", "STD", 1)
ALMIRAH = ("two-door-steel-almirah-with-locker", "183", 1)
BED = ("sheesham-wood-bed-with-headboard", "Q", 1)
BEDSIDE = ("bedside-table-with-drawer", "STD", 2)
TABLE = ("teak-wood-coffee-table", "STD", 1)
MIRROR = ("round-wall-mirror-brass-frame", "STD", 1)
RUG = ("hand-woven-jute-rug", "STD", 1)
CUSHIONS = ("cotton-cushion-covers-set-of-two", "STD", 3)
KIDS_COT = ("kids-single-cot-with-two-drawers", "STD", 1)
STUDY = ("kids-study-table-with-shelf", "STD", 1)
CLOCK = ("wooden-wall-clock", "STD", 1)
CHAIR = ("accent-armchair-teal-fabric", "STD", 2)

# Oldest first: ((month, day) in 2026, hour, status, lines). Numbered in this order.
HISTORY = [
    ((4, 6), 11, "delivered", [SOFA]),
    ((4, 18), 16, "delivered", [BED, BEDSIDE]),
    ((5, 2), 10, "cancelled", [CABINET]),
    ((5, 21), 19, "delivered", [KIDS_COT, STUDY, CUSHIONS]),
    ((6, 8), 12, "delivered", [LOCKER, COT, CABINET, BOOKCASE]),
    ((6, 27), 9, "delivered", [CLOCK]),
    ((7, 11), 14, "delivered", [DINING, RUG]),
    ((7, 30), 20, "cancelled", [L_SOFA, CUSHIONS, RUG, TABLE, MIRROR]),
    ((8, 14), 11, "delivered", [ALMIRAH]),
    ((8, 29), 17, "delivered", [CHAIR, TABLE, MIRROR]),
    ((9, 12), 13, "delivered", [COT, BEDSIDE]),
    ((9, 26), 10, "delivered", [BOOKCASE, SOFA, RUG, CUSHIONS, CLOCK, MIRROR]),
    ((10, 9), 18, "delivered", [WARDROBE]),
    ((10, 24), 12, "cancelled", [STUDY, CLOCK]),
    ((11, 7), 15, "delivered", [LOCKER, ALMIRAH]),
    ((11, 19), 11, "delivered", [BED, BEDSIDE, RUG, MIRROR]),
    ((12, 1), 10, "cancelled", [CHAIR]),
    ((12, 4), 16, "delivered", [KIDS_COT, STUDY, CUSHIONS]),
    ((12, 11), 12, "dispatched", [LOCKER, COT, CABINET, BOOKCASE, ALMIRAH, CLOCK]),
    ((12, 16), 19, "dispatched", [SOFA]),
    ((12, 20), 11, "processing", [L_SOFA, DINING, CUSHIONS]),
    ((12, 23), 17, "processing", [COT, BEDSIDE]),
    ((12, 28), 13, "confirmed", [BOOKCASE, TABLE, RUG, CLOCK]),
    ((12, 30), 20, "pending_payment", [ALMIRAH, MIRROR]),
]
# How many days after the order each status came.
REACHED = {"confirmed": 0, "processing": 1, "dispatched": 4, "delivered": 7}


def _history_events(placed, status):
    if status == "pending_payment":
        return []
    if status == "cancelled":
        days = {"confirmed": 0, "cancelled": 1}
    else:
        names = list(REACHED)
        days = {name: REACHED[name] for name in names[: names.index(status) + 1]}
    return [
        {"status": name, "at": (placed + timedelta(days=count)).isoformat()}
        for name, count in days.items()
    ]


def user_orders(user) -> list[dict]:
    """This user's own 24 sample orders (sample mode only). The UUIDs come from the user's id,
    so no other user's page, link or tracking finds them."""
    if not enabled() or user is None or not user.is_authenticated:
        return []
    from catalog import sample

    products = sample.sample_products()
    lines = {}
    name = user.first_name or "Asha Menon"
    phone = user.phone or "+919876543210"
    address = _address(
        name, phone, "12/406, Sree Nilayam", "Kaloor Kadavanthra Road", "Kochi", "682017", "32"
    )
    orders = []
    for index, (day, hour, status, chosen) in enumerate(HISTORY, start=1):
        placed = _at(day, hour)
        for line in chosen:
            lines[line] = lines.get(line) or _line(*line, products)
        sent = status in ("dispatched", "delivered")
        order = build_order(
            [lines[line] for line in chosen],
            "",
            contact={"name": name, "email": user.email, "phone": phone},
            shipping=address,
            billing=None,
            number=f"{PREFIX}/{financial_year(india_date(placed))}/{8000 + index:05d}",
            placed_at=placed,
            status=status,
            events=_history_events(placed, status),
            courier="Sample Courier" if sent else "",
            tracking_number=f"SMPL80000000{index:02d}" if sent else "",
            order_uuid=uuid.uuid5(uuid.NAMESPACE_URL, f"qnc-sample-history-{user.pk}-{index}"),
        )
        order["user_id"] = user.pk
        orders.append(order)
    return orders


def _placed(session) -> list[dict]:
    return list((session.get(SESSION_KEY) or {}).values()) if session is not None else []


def _all(session, user=None):
    """Every order this visitor may open, one source at a time."""
    if enabled():
        yield from _placed(session)
        yield from fixed_orders()
        yield from user_orders(user)


def history(session, user) -> list[dict]:
    """The order history page's orders: only this user's own (placed in this session, and their
    sample orders), newest first by order date, then order number. Always empty with samples
    off. S3: Order.objects.filter(user=request.user) in the same order."""
    if not enabled():
        return []
    own = [order for order in _placed(session) if order.get("user_id") == user.pk]
    return sorted(
        own + user_orders(user),
        key=lambda order: (datetime.fromisoformat(order["placed_at"]), order["number"]),
        reverse=True,
    )


def find(session, order_uuid, user=None) -> dict | None:
    """An order by UUID: one placed in this session, a fixed sample or one of this user's."""
    return next((o for o in _all(session, user) if o["uuid"] == str(order_uuid)), None)


def lookup(session, number, contact, user=None) -> dict | None:
    """The tracking form: an order whose number matches (spaces and capitals ignored) and whose
    phone or email is the one given. None for any mismatch, without saying which."""
    wanted = normalise_number(number)
    contact = str(contact or "").strip()
    if "@" in contact:

        def matches(order):
            return order["email"].lower() == contact.lower()
    else:
        phone = normalise_phone(contact)

        def matches(order):
            return phone is not None and order["phone"] == phone

    for order in _all(session, user):
        if normalise_number(order["number"]) == wanted and matches(order):
            return order
    return None


def amounts(order) -> dict:
    """The order's summary amounts as Decimals, for the templates."""
    return {
        key: Decimal(value) if value is not None else None
        for key, value in order["numbers"].items()
    }
