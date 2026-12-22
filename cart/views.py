"""The cart page (PRD page 11, docs/DESIGN.md "Cart") and Add to cart, on the S1 session cart
(cart.session_cart). No models until S3.

Money: every line total and the GST come from core.tax.calculate_gst (PRD section 3, rule 2).
The page also carries, for each line, calculate_gst's result for every quantity from 1 to 10,
so static/js/cart.js only picks and adds those numbers when a quantity changes. GST is rounded
per line, so the sum of the lines always equals calculate_gst over the whole cart.
"""

from django.conf import settings
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from cart import session_cart
from core.tax import calculate_gst

# Until checkout knows the delivery state (CHK-05), the cart shows GST for the seller's own
# state. Prices include GST (D1), so the total never changes; at checkout only the split
# between CGST, SGST and IGST can, by at most a paisa a line.
EMPTY_CARDS = 4


def _wants_json(request) -> bool:
    return request.headers.get("Accept", "").startswith("application/json")


def _paise(amount) -> int:
    return int(amount * 100)


def cart_lines_context(lines) -> dict:
    """The cart's lines and summary, every number from calculate_gst."""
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
                "url": url,
                "image": picture(line.page.pictures[0], ""),
                "made_to_order": variant.made_to_order,
                "price": variant.price,
                "mrp": variant.mrp,
                "quantity": line.quantity,
                "line_total": steps[line.quantity - 1].line_total,
                "totals": ",".join(str(_paise(s.line_total)) for s in steps),
                "gst": ",".join(str(_paise(s.cgst + s.sgst + s.igst)) for s in steps),
            }
        )
    result = (
        calculate_gst([session_cart.tax_line(line) for line in lines], state) if lines else None
    )
    return {
        "lines": views,
        "item_count": sum(line.quantity for line in lines),
        "subtotal": result.total if result else 0,
        "total": result.total if result else 0,
        "gst_total": result.tax_total if result else 0,
        "max_quantity": session_cart.MAX_QUANTITY,
    }


def empty_cards():
    from catalog import sample
    from core.home_sample import FEATURED

    return sample.cards(FEATURED[:EMPTY_CARDS])


@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
def cart(request):
    """/cart/. GET shows the session cart (?state=empty shows the empty cart, for review).
    POST is the no-JavaScript form for a line (action=update, remove, restore or clear); it
    answers JSON to static/js/cart.js and redirects back otherwise."""
    if request.method == "POST":
        return _change(request)
    session_cart.open_cart(request.session)
    lines = session_cart.lines(request.session)
    removed = request.session.pop("cart_removed", None)
    if request.GET.get("state") == "empty":
        lines, removed = [], None
    context = cart_lines_context(lines)
    context.update(
        {
            "removed": removed,
            "empty_cards": empty_cards(),
            "can_clear": session_cart.enabled(),
            "crumbs": [{"label": "Home", "url": reverse("home")}, {"label": "Cart"}],
        }
    )
    return render(request, "cart/cart.html", context)


def _change(request):
    post = request.POST
    action = post.get("action")
    sku = post.get("sku", "")
    session = request.session
    result = None
    if not session_cart.enabled():
        result = session_cart.Result(False, "The cart is not open yet.", 0)
    elif action == "update":
        current = session_cart.quantity_of(session, sku) or 1
        try:
            quantity = int(post.get("quantity") or current)
            step = int(post.get("step") or 0)
        except ValueError:
            quantity, step = current, 0
        result = session_cart.set_quantity(session, sku, quantity + max(-1, min(1, step)))
    elif action == "remove":
        removed = session_cart.remove(session, sku)
        if removed and not _wants_json(request):
            found = session_cart.find(sku)
            quantity, position = removed
            session["cart_removed"] = {
                "sku": sku,
                "quantity": quantity,
                "position": position,
                "name": found[0].product.name if found else "The item",
            }
        result = session_cart.Result(bool(removed), "", session_cart.count(session))
    elif action == "restore":
        try:
            position = int(post.get("position", ""))
        except ValueError:
            position = None
        result = session_cart.restore(session, sku, post.get("quantity"), position)
    elif action == "clear":
        session_cart.clear(session)
        result = session_cart.Result(True, "", 0)
    else:
        result = session_cart.Result(False, "Unknown change.", session_cart.count(session))
    if _wants_json(request):
        return JsonResponse(
            {"ok": result.ok, "message": result.message, "count": result.count},
            status=200 if result.ok else 400,
        )
    if not result.ok and result.message:
        messages.error(request, result.message)
    return redirect("cart:cart")


@require_POST
def add(request):
    """/cart/add/: Add to cart from the product page (variant and quantity). JSON for
    static/js/product.js; without JavaScript, to the cart page, or back to the product page
    with the reason when it is refused."""
    sku = request.POST.get("variant", "")
    result = session_cart.add(request.session, sku, request.POST.get("quantity"))
    if _wants_json(request):
        return JsonResponse(
            {"ok": result.ok, "message": result.message, "count": result.count},
            status=200 if result.ok else 400,
        )
    if result.ok:
        messages.success(request, result.message)
        return redirect("cart:cart")
    messages.error(request, result.message)
    found = session_cart.find(sku)
    if found:
        from catalog import sample

        return redirect(sample.product_url(found[0].product.slug))
    return redirect("cart:cart")
