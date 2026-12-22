"""The cart page (PRD page 11, docs/DESIGN.md §8.7 "Cart") and Add to cart, on the S1 session
cart (cart.session_cart). No models until S3.

Money: every line total, the subtotal, the total and the GST come from core.tax.calculate_gst
(PRD section 3, rule 2); a coupon's discount and its split across the lines come from
cart.coupons. Each line also carries calculate_gst's line total and GST for every quantity from
1 to 10, so static/js/cart.js can update a line (and, without a coupon, the summary) at once;
with a coupon it asks the server for the new summary instead.
"""

from decimal import Decimal

from django.conf import settings
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from cart import coupons, session_cart
from core.tax import calculate_gst
from core.templatetags.money import inr

# Until checkout knows the delivery state (CHK-05), the cart shows GST for the seller's own
# state. Prices include GST (D1), so the total never changes at checkout; only the split
# between CGST and SGST or IGST can.
PICKS_LIMIT = 12
COUPON_MESSAGE = "cart_coupon_message"  # for the next page, without JavaScript
REMOVED = "cart_removed"
NOTICE = "cart_notice"  # after an add without JavaScript: the message and the line to light


def _wants_json(request) -> bool:
    return request.headers.get("Accept", "").startswith("application/json")


def _paise(amount) -> int:
    return int(Decimal(amount) * 100)


def _rupees(paise: int) -> Decimal:
    return Decimal(paise).scaleb(-2)


# ---------- The numbers ----------


def line_views(lines) -> list[dict]:
    """Each line as the template shows it, with calculate_gst's numbers for quantities 1-10."""
    from catalog import sample
    from core.home_sample import picture

    state = settings.SELLER_STATE_CODE
    views = []
    for line in lines:
        steps = [
            calculate_gst([session_cart.tax_line(line, q)], state).lines[0]
            for q in range(1, session_cart.MAX_QUANTITY + 1)
        ]
        product, variant = line.page.product, line.variant
        url = sample.product_url(product.slug)
        if line.page.option_label:
            url += f"?variant={variant.sku}"
        views.append(
            {
                "sku": variant.sku,
                "name": product.name,
                "label": variant.label,
                "material": product.material,
                "url": url,
                "image": picture(line.page.pictures[0], ""),
                "made_to_order": variant.made_to_order,
                "price": variant.price,
                "mrp": variant.mrp,
                "has_saving": bool(variant.mrp and variant.mrp > variant.price),
                "quantity": line.quantity,
                "line_total": steps[line.quantity - 1].line_total,
                "totals": ",".join(str(_paise(s.line_total)) for s in steps),
                "gst": ",".join(str(_paise(s.cgst + s.sgst + s.igst)) for s in steps),
            }
        )
    return views


def summary(lines, code="", state=None, extra=()) -> dict:
    """The order summary. With a coupon that can be used: the discount (cart.coupons) is split
    across the lines and calculate_gst gets each discounted line as one amount.

    Checkout (orders.checkout) also passes the place of supply (CHK-05: the delivery state;
    the seller's state until one is chosen) and extra lines that the coupon does not touch:
    the delivery line from orders.delivery.delivery_tax_line (CHK-06)."""
    state = state or settings.SELLER_STATE_CODE
    extra = list(extra)
    tax_lines = [session_cart.tax_line(line) for line in lines]
    plain = calculate_gst(tax_lines, state) if lines else None
    subtotal = plain.total if plain else Decimal(0)
    result, applied, check, shares = plain, "", None, []
    products = tax_lines
    if code and lines:
        check = coupons.check(code, subtotal)
        if check.ok:
            applied = coupons.normalise(code)
            line_paise = [_paise(gst_line.line_total) for gst_line in plain.lines]
            shares = coupons.allocate(_paise(check.discount), line_paise)
            products = [
                dict(tax_line, unit_price=_rupees(amount - share), quantity=1)
                for tax_line, amount, share in zip(tax_lines, line_paise, shares, strict=True)
            ]
    if lines and (applied or extra):
        result = calculate_gst(products + extra, state)
    zero = Decimal(0)
    return {
        "item_count": sum(line.quantity for line in lines),
        "subtotal": subtotal,
        "coupon": applied,
        "discount": check.discount if applied else zero,
        "shares": shares,
        "extra": [gst_line.line_total for gst_line in result.lines[len(products) :]]
        if result
        else [],
        "state": state,
        "taxable": result.taxable_total if result else zero,
        "cgst": result.cgst_total if result else zero,
        "sgst": result.sgst_total if result else zero,
        "igst": result.igst_total if result else zero,
        "total": result.total if result else zero,
        "gst_total": result.tax_total if result else zero,
        "refused": check if code and lines and not applied else None,
    }


def cart_state(session) -> dict:
    """The session cart's lines and summary. The coupon is checked again every time: one the
    cart no longer qualifies for is taken off, with a message."""
    lines = session_cart.lines(session)
    code = session_cart.coupon(session)
    numbers = summary(lines, code)
    dropped = ""
    if code and not numbers["coupon"]:
        session_cart.set_coupon(session, "")
        if lines and numbers["refused"]:
            reason = numbers["refused"].message
            if reason.startswith(coupons.normalise(code) + " needs"):
                reason = "it" + reason[len(coupons.normalise(code)) :]
            else:
                reason = "this code isn't valid."
            dropped = f"{coupons.normalise(code)} was removed: {reason}"
    return {"lines": lines, "summary": numbers, "dropped": dropped}


def picks(lines, limit=PICKS_LIMIT) -> list[dict]:
    """'Picked for your cart': products from the cart's sub-categories first, then from its
    categories, in Featured order, never one already in the cart and only ones that can be
    bought. An empty cart gets the home page's featured products."""
    from catalog import sample
    from core.home_sample import FEATURED

    products = sample.sample_products()
    in_cart = {line.page.product.slug for line in lines}
    if lines:
        subs = {(line.page.product.category, line.page.product.sub) for line in lines}
        categories = {line.page.product.category for line in lines}
        first = [p for p in products if (p.category, p.sub) in subs]
        then = [p for p in products if p.category in categories and (p.category, p.sub) not in subs]
        candidates = first + then
    else:
        by_slug = {p.slug: p for p in products}
        candidates = [by_slug[slug] for slug in FEATURED if slug in by_slug]
    cards = []
    for product in candidates:
        if product.slug in in_cart:
            continue
        card = sample.rail_card(product)
        if card is None:
            continue
        cards.append(card)
        if len(cards) == limit:
            break
    return cards


def page_context(lines, numbers, *, coupon_message=None, removed=None) -> dict:
    """Everything templates/cart/cart.html (and /ui/) shows."""
    views = line_views(lines)
    for view, share in zip(views, numbers["shares"] or [0] * len(views), strict=True):
        view["share"] = _rupees(share)
    return {
        "lines": views,
        **numbers,
        "max_quantity": session_cart.MAX_QUANTITY,
        "coupons_on": session_cart.enabled(),
        "coupon_message": coupon_message,
        "removed": removed,
        "picks": picks(lines),
        "can_clear": session_cart.enabled(),
    }


def applied_text(numbers, replaced="") -> str:
    code = numbers["coupon"]
    start = f"{code} replaced {replaced}." if replaced else f"{code} applied."
    return f"{start} You save {inr(numbers['discount'])}."


# ---------- The page ----------


@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
def cart(request):
    """/cart/. GET shows the session cart (?state=empty shows the empty cart, for review).
    POST is a form from the page: action=update, remove, restore, clear, coupon or
    coupon_remove. It answers JSON (with the new summary) to static/js/cart.js and redirects
    back otherwise."""
    if request.method == "POST":
        return _change(request)
    session = request.session
    session_cart.open_cart(session)
    state = cart_state(session)
    message = session.pop(COUPON_MESSAGE, None)
    if state["dropped"]:
        message = {"kind": "error", "text": state["dropped"]}
    removed = session.pop(REMOVED, None)
    notice = session.pop(NOTICE, None)
    lines, numbers = state["lines"], state["summary"]
    if request.GET.get("state") == "empty":
        lines, numbers, removed, message, notice = [], summary([]), None, None, None
    context = page_context(lines, numbers, coupon_message=message, removed=removed)
    context["notice"] = notice
    context["added_sku"] = notice["sku"] if notice and notice["kind"] == "success" else ""
    context["crumbs"] = [{"label": "Home", "url": reverse("home")}, {"label": "Cart"}]
    return render(request, "cart/cart.html", context)


def _coupon(session, code):
    """Applies a code. Returns (ok, message) for the coupon panel."""
    if not session_cart.enabled():
        return False, "Coupons are not open yet."
    if not coupons.normalise(code):
        return False, "Enter a coupon code."
    lines = session_cart.lines(session)
    if not lines:
        return False, "Add something to your cart first."
    check = coupons.check(code, summary(lines)["subtotal"])
    if not check.ok:
        return False, check.message
    old = session_cart.coupon(session)
    session_cart.set_coupon(session, coupons.normalise(code))
    numbers = summary(lines, code)
    replaced = old if old and old != numbers["coupon"] else ""
    return True, applied_text(numbers, replaced)


def _change(request):
    post = request.POST
    action = post.get("action")
    sku = post.get("sku", "")
    session = request.session
    wants_json = _wants_json(request)
    coupon_message = None
    if not session_cart.enabled():
        result = session_cart.Result(False, "The cart is not open yet.", 0)
    elif action == "update":
        current = session_cart.quantity_of(session, sku) or 1
        try:
            quantity = int(post.get("quantity") or current)
            step = int(post.get("step") or 0)
        except ValueError:
            quantity, step = current, 0
        if quantity <= 0 and step == 0:  # A typed 0 removes the line.
            action = "remove"
        else:  # One less stops at 1 (its button is off there).
            quantity = max(1, quantity + max(-1, min(1, step)))
            result = session_cart.set_quantity(session, sku, quantity)
    if session_cart.enabled() and action == "remove":
        removed = session_cart.remove(session, sku)
        if removed and not wants_json:
            found = session_cart.find(sku)
            quantity, position = removed
            session[REMOVED] = {
                "sku": sku,
                "quantity": quantity,
                "position": position,
                "name": found[0].product.name if found else "The item",
            }
        result = session_cart.Result(bool(removed), "", session_cart.count(session))
    elif session_cart.enabled() and action == "restore":
        try:
            position = int(post.get("position", ""))
        except ValueError:
            position = None
        result = session_cart.restore(session, sku, post.get("quantity"), position)
    elif session_cart.enabled() and action == "clear":
        session_cart.clear(session)
        result = session_cart.Result(True, "", 0)
    elif session_cart.enabled() and action == "coupon":
        ok, text = _coupon(session, post.get("code"))
        coupon_message = {"kind": "success" if ok else "error", "text": text}
        result = session_cart.Result(ok, text, session_cart.count(session))
    elif session_cart.enabled() and action == "coupon_remove":
        old = session_cart.coupon(session)
        session_cart.set_coupon(session, "")
        text = f"{old} removed." if old else ""
        coupon_message = {"kind": "info", "text": text} if text else None
        result = session_cart.Result(True, text, session_cart.count(session))
    elif session_cart.enabled() and action != "update":
        result = session_cart.Result(False, "Unknown change.", session_cart.count(session))

    # Every change checks the coupon again (it may no longer reach its minimum).
    state = cart_state(session)
    if state["dropped"]:
        coupon_message = {"kind": "error", "text": state["dropped"]}
    if wants_json:
        return JsonResponse(
            {
                "ok": result.ok,
                "message": result.message,
                "count": session_cart.count(session),
                **_summary_reply(request, state, coupon_message),
            },
            status=200 if result.ok else 400,
        )
    if coupon_message:
        session[COUPON_MESSAGE] = coupon_message
    if not result.ok and result.message and action not in ("coupon",):
        messages.error(request, result.message)
    return redirect("cart:cart")


def _summary_reply(request, state, coupon_message) -> dict:
    """The new summary for static/js/cart.js: the totals and the coupon panel as HTML (the
    same partials as the page), and the bar's total."""
    numbers = state["summary"]
    context = page_context(state["lines"], numbers, coupon_message=coupon_message)
    context.pop("picks")
    return {
        "summary": {
            "totals": render_to_string("cart/_totals.html", context, request=request),
            "coupon": render_to_string("cart/_coupon.html", context, request=request),
            "total": inr(numbers["total"]),
            "has_coupon": bool(numbers["coupon"]),
            "dropped": state["dropped"],
        }
    }


# ---------- Add to cart ----------


@require_POST
def add(request):
    """/cart/add/: Add to cart from the product page (its buy block and "You may also like")
    and from "Picked for your cart" (variant and quantity). JSON for static/js/product.js.
    Without JavaScript: to the cart page, with the message at the top of the items panel and
    the line lit; a refusal from a product page goes back there with the reason, one from the
    cart page shows it in the items panel."""
    sku = request.POST.get("variant", "")
    result = session_cart.add(request.session, sku, request.POST.get("quantity"))
    if _wants_json(request):
        return JsonResponse(
            {"ok": result.ok, "message": result.message, "count": result.count},
            status=200 if result.ok else 400,
        )
    if result.ok:
        # Shown at the top of the cart's items panel, with the line lit for 1.5 s.
        request.session[NOTICE] = {"kind": "success", "text": result.message, "sku": sku}
        return redirect("cart:cart")
    found = session_cart.find(sku)
    if request.POST.get("from") == "cart" or not found:
        request.session[NOTICE] = {"kind": "error", "text": result.message, "sku": ""}
        return redirect("cart:cart")
    # A refusal on a product page goes back there, with the reason at the top.
    from catalog import sample

    messages.error(request, result.message)
    return redirect(sample.product_url(found[0].product.slug))
