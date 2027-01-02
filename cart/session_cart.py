"""The cart, kept in the visitor's session (no models until S3: docs/DATA_MODEL.md, "cart").

The session holds only SKUs and quantities, never prices (CHK-03): request.session["cart"] is
{"items": [[sku, quantity], ...], "opened": bool, "coupon": code or ""}. Products and prices come
from the shop's source (CATALOGUE_SOURCE) each time the cart is shown.

With the real products the cart is always open. With the samples it is open only while
SHOW_SAMPLE_CONTENT is True, because their tax codes are placeholders (catalog.sample).

lines() checks every line against the shop. A product that is hidden, archived or sold out is taken
out, and a quantity above the stock goes down to it. The customer is told once, in
request.session["cart_changes"], on the next cart or checkout page (take_changes()).

On the samples, "opened" is set the first time /cart/ is opened in a session. If the cart is still
empty then, it is filled with cart.sample.SAMPLE_CART, so the client sees a filled cart. "Clear
cart" and removing every line leave it empty after that.
"""

from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings

from cart.sample import SAMPLE_CART
from catalog.listing import get_shop
from core.home_sample import picture

SESSION_KEY = "cart"
CHANGES = "cart_changes"
MAX_QUANTITY = 10
MAX_LINES = 30  # Keeps the session small; far more than a furniture order needs.


@dataclass
class Line:
    page: object  # catalog.product.LinePage, or a sample's whole ProductPage
    variant: object  # catalog.product.Variant
    quantity: int


@dataclass
class Result:
    ok: bool
    message: str
    count: int
    quantity: int = 0  # The line's quantity after the change.


def enabled() -> bool:
    return settings.CATALOGUE_SOURCE == "database" or settings.SHOW_SAMPLE_CONTENT


def find(sku):
    """(page, Variant) for a SKU such as STL-0017-183, or None when the shop doesn't list it. The
    variant may be out of stock: the caller checks variant.available."""
    return get_shop().variants([str(sku)]).get(str(sku))


def limit(variant) -> int:
    """The most of it that one cart can hold: MAX_QUANTITY, or the stock when that is less."""
    return MAX_QUANTITY if variant.stock is None else min(MAX_QUANTITY, variant.stock)


def line_picture(page, variant) -> dict | None:
    """The variant's own photo, or the product's first."""
    if not page.pictures:
        return None
    found = page.pictures[variant.picture or 0]
    return found if isinstance(found, dict) else picture(found)  # a sample's file name


def describe(page, variant) -> str:
    """'Two door steel almirah with locker, 183 cm', or the name alone."""
    name = page.product.name
    return f"{name}, {variant.label}" if variant.label else name


def parse_quantity(value) -> int | None:
    """A whole number from 1 to MAX_QUANTITY, or None."""
    text = str(value if value is not None else "").strip()
    if not text.isdigit():
        return None
    number = int(text)
    return number if 1 <= number <= MAX_QUANTITY else None


def _data(session) -> dict:
    data = session.get(SESSION_KEY)
    if not isinstance(data, dict):
        data = {"items": [], "opened": False, "coupon": ""}
    items = [
        [str(sku), int(qty)]
        for sku, qty in data.get("items", [])
        if isinstance(qty, int) and 1 <= qty <= MAX_QUANTITY
    ]
    return {
        "items": items[:MAX_LINES],
        "opened": bool(data.get("opened")),
        "coupon": str(data.get("coupon") or ""),
    }


def _save(session, data) -> None:
    session[SESSION_KEY] = data


def count(session) -> int:
    """Items in the cart, for the header: the sum of the quantities."""
    if not enabled() or session is None:
        return 0
    return sum(qty for _sku, qty in _data(session)["items"])


def quantity_of(session, sku) -> int:
    """The quantity of one SKU in the cart, 0 if it is not there."""
    return next((qty for item_sku, qty in _data(session)["items"] if item_sku == sku), 0)


def sample_lines() -> list[Line]:
    """cart.sample.SAMPLE_CART as lines, without a session (the /ui/ preview and tests)."""
    from catalog import sample

    result = []
    for slug, code, quantity in SAMPLE_CART:
        page = sample.product_page(slug)
        variant = next(v for v in page.variants if v.sku.endswith(f"-{code}"))
        result.append(Line(page, variant, quantity))
    return result


def starts_filled() -> bool:
    """Whether a new visitor's cart starts with the sample cart: only on the sample products."""
    return settings.CATALOGUE_SOURCE == "sample" and settings.SHOW_SAMPLE_CONTENT


def open_cart(session) -> None:
    """Called when /cart/ is shown. The first time in a session, an empty cart gets the sample
    cart (starts_filled)."""
    if not starts_filled():
        return
    data = _data(session)
    if data["opened"]:
        return
    data["opened"] = True
    if not data["items"]:
        data["items"] = [[line.variant.sku, line.quantity] for line in sample_lines()]
    _save(session, data)


def lines(session) -> list[Line]:
    """The cart's lines, checked against the shop. What can no longer be bought is taken out, and
    a quantity above the stock goes down to it. Both are noted for take_changes()."""
    if not enabled():
        return []
    data = _data(session)
    shop = get_shop()
    found = shop.variants([sku for sku, _quantity in data["items"]])
    gone = [sku for sku, _quantity in data["items"] if sku not in found]
    names = shop.names(gone) if gone else {}
    result, kept, changes = [], [], []
    for sku, quantity in data["items"]:
        if sku not in found:
            name = names.get(sku, "An item")
            changes.append(f"{name} is no longer sold, so we took it out of your cart.")
            continue
        page, variant = found[sku]
        name = describe(page, variant)
        if not variant.available:
            changes.append(f"{name} is out of stock now, so we took it out of your cart.")
            continue
        if quantity > limit(variant):
            quantity = limit(variant)
            changes.append(f"We have only {quantity} of {name}, so we changed the quantity.")
        result.append(Line(page, variant, quantity))
        kept.append([sku, quantity])
    if changes:
        data["items"] = kept
        _save(session, data)
        session[CHANGES] = list(dict.fromkeys([*session.get(CHANGES, []), *changes]))
    return result


def has_changes(session) -> bool:
    return bool(session.get(CHANGES))


def take_changes(session) -> list[str]:
    """What lines() changed since the customer was last told. Each is given once."""
    return session.pop(CHANGES, [])


def add(session, sku, quantity) -> Result:
    """Adds a variant. The same variant again adds to its quantity, up to MAX_QUANTITY."""
    if not enabled():
        return Result(False, "The cart is not open yet. Please ask us about this product.", 0)
    number = parse_quantity(quantity)
    if number is None:
        return Result(False, f"Choose a quantity from 1 to {MAX_QUANTITY}.", count(session))
    found = find(sku)
    if found is None:
        name = get_shop().names([sku]).get(sku)
        message = (
            f"Sorry, {name} is no longer sold, so it was not added."
            if name
            else "We could not find that product. Please choose it again from the shop."
        )
        return Result(False, message, count(session))
    page, variant = found
    if not variant.available:
        return Result(
            False,
            f"Sorry, {describe(page, variant)} is out of stock, so it was not added.",
            count(session),
        )
    data = _data(session)
    line = next((item for item in data["items"] if item[0] == variant.sku), None)
    if line is None and len(data["items"]) >= MAX_LINES:
        return Result(False, "Your cart is full. Remove something first.", count(session))
    before = line[1] if line else 0
    most = limit(variant)
    by_stock = most < MAX_QUANTITY
    if before >= most:
        if by_stock:
            message = f"You already have {before} of this in your cart. That is all we have."
        else:
            message = f"You already have {most} of this in your cart, the most for one item."
        return Result(False, message, count(session), before)
    after = min(most, before + number)
    if line:
        line[1] = after
    else:
        data["items"].append([variant.sku, after])
    _save(session, data)
    if before + number <= most:
        message = f"{describe(page, variant)} added to your cart."
    elif by_stock:
        message = f"Your cart now has {after} of this. That is all we have."
    else:
        message = f"Your cart now has {most} of this, the most for one item."
    return Result(True, message, count(session), after)


def set_quantity(session, sku, quantity) -> Result:
    """Sets a line's quantity, kept from 1 to MAX_QUANTITY (and lines() keeps it to the stock); 0
    removes the line (use remove() for that, which gives Undo). Unknown lines are ignored."""
    data = _data(session)
    line = next((item for item in data["items"] if item[0] == sku), None)
    if line is None:
        return Result(False, "That item is no longer in your cart.", count(session))
    line[1] = max(1, min(MAX_QUANTITY, int(quantity)))
    _save(session, data)
    return Result(True, "", count(session), line[1])


def remove(session, sku):
    """Removes a line. Returns (quantity, position) for Undo, or None."""
    data = _data(session)
    for position, (item_sku, quantity) in enumerate(data["items"]):
        if item_sku == sku:
            del data["items"][position]
            _save(session, data)
            return quantity, position
    return None


def restore(session, sku, quantity, position) -> Result:
    """Undo for Remove: puts the line back at its place (or adds to it if it came back)."""
    number = parse_quantity(quantity)
    found = find(sku)
    if number is None or found is None or not found[1].available:
        return Result(False, "That item could not be put back.", count(session))
    data = _data(session)
    line = next((item for item in data["items"] if item[0] == sku), None)
    if line:
        line[1] = min(MAX_QUANTITY, line[1] + number)
    elif len(data["items"]) >= MAX_LINES:
        return Result(False, "Your cart is full. Remove something first.", count(session))
    else:
        place = position if isinstance(position, int) and position >= 0 else len(data["items"])
        data["items"].insert(min(place, len(data["items"])), [sku, number])
    _save(session, data)
    return Result(True, "", count(session), number)


def clear(session) -> None:
    data = _data(session)
    data["items"] = []
    data["opened"] = True
    data["coupon"] = ""
    _save(session, data)
    take_changes(session)


def coupon(session) -> str:
    """The coupon code on the cart, or "". cart.coupons checks it against the cart."""
    if not enabled() or session is None:
        return ""
    return _data(session)["coupon"]


def set_coupon(session, code) -> None:
    """One coupon at a time: a new code replaces the old one; "" removes it."""
    data = _data(session)
    data["coupon"] = code
    _save(session, data)


def tax_line(line: Line, quantity: int | None = None) -> dict:
    """The core.tax.calculate_gst input for a line. Store prices include GST (PRD D1)."""
    hsn, code_type, rate = line.page.product.tax
    return {
        "unit_price": Decimal(line.variant.price),
        "quantity": quantity if quantity is not None else line.quantity,
        "hsn_code": hsn,
        "code_type": code_type,
        "gst_rate": rate,
        "price_includes_tax": True,
    }
