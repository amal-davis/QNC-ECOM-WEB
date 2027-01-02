"""Checkout, sample payment, the order page and order tracking (PRD CHK-01 to CHK-09, PAY,
ORD-01 to ORD-03; docs/DESIGN.md §8.9 to §8.11). S1: session data only, no models.

Every page here is private: noindex in its template, and Cache-Control: no-store (private_page).
Every form has a CSRF token.

Where S3 plugs in: the review step's "Pay" calls orders.services.create_order(...) (CHK-08) and
goes to the pay page /checkout/pay/<order-uuid>/ (PRD page 13), which opens Razorpay. The order
is marked paid only when Razorpay confirms it server to server (PAY-03); the browser's return
only decides which screen to show (PRD page 14). Until then, while SHOW_SAMPLE_CONTENT is True,
/checkout/pay/ is a clearly labelled sample payment page; with it False, "Pay" is disabled.
"""

from functools import wraps
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.cache import add_never_cache_headers, patch_cache_control
from django.views.decorators.http import require_http_methods

from accounts import ratelimit
from accounts.forms import TOO_MANY
from cart import session_cart
from catalog.sample import CATEGORIES
from core.home_sample import picture
from core.policies import checkout_open
from core.tax import state_name
from core.templatetags.money import inr
from orders import checkout as co
from orders import sample, status
from orders.delivery import CONTACT_US, MADE_TO_ORDER, SAMPLE_NOT_SERVED
from orders.forms import (
    AddressForm,
    BillingForm,
    ContactForm,
    ReviewForm,
    TrackForm,
    address_lines,
)
from orders.links import order_url, token_ok

NOT_FOUND = "We couldn't find an order with those details."
NOT_FOUND_HELP = (
    "Check the order number in your confirmation and use the same phone or email as on the order."
)
PAYMENT_FAILED = "Your payment didn't go through."
PAYMENT_FAILED_HELP = (
    "No money was taken. Your cart is saved, so you can try again or choose another way to pay."
)
PAYMENT_NOT_READY = "Online payment is being set up."
HISTORY = "Order history"
ORDER = "Order details"
PENDING = {
    "say": "Payment is pending. We'll confirm your order once we receive your payment.",
    "tag": "Payment pending",
}
# Set by the payment step: the UUID of the order whose thank-you page has not been shown yet.
JUST_PLACED = "order_just_placed"
TRACK_IP = ratelimit.Limit("track-ip", 5, 15 * 60)  # failed tracking tries from one address


def private_page(view):
    """Never stored by any cache: these pages hold an address, a phone or an order."""

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        response = view(request, *args, **kwargs)
        add_never_cache_headers(response)
        patch_cache_control(response, no_store=True, private=True)
        return response

    return wrapped


def _wants_json(request) -> bool:
    return request.headers.get("Accept", "").startswith("application/json")


def _checkout_url(step=""):
    return reverse("orders:checkout") + (f"#step-{step}" if step else "")


def _login_url(name="accounts:login"):
    return f"{reverse(name)}?{urlencode({'next': reverse('orders:checkout')})}"


def needs_policies(view):
    """Checkout is closed until the Terms, Refund and Shipping policies are published: back to
    the cart, which says so in place of its button (core.policies.checkout_open)."""

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if checkout_open():
            return view(request, *args, **kwargs)
        if _wants_json(request):
            return JsonResponse({"ok": False, "redirect": reverse("cart:cart")})
        return redirect("cart:cart")

    return wrapped


# ---------- Checkout ----------


def _initial_forms(state, user):
    saved = state.saved
    contact = saved.get("contact") or {"phone": user.phone[3:] if user.phone else ""}
    address = saved.get("address") or {"name": user.first_name, "phone": contact.get("phone", "")}
    billing = saved.get("billing") or {"same": True}
    return {
        "contact": ContactForm(initial={"phone": _national(contact.get("phone", ""))}),
        "address": AddressForm(initial={**address, "phone": _national(address.get("phone", ""))}),
        "billing": BillingForm(
            initial={
                "same_as_delivery": billing.get("same", True),
                "gstin": billing.get("gstin", ""),
                "company_name": billing.get("company_name", ""),
            }
        ),
        "billing_address": AddressForm(
            prefix="billing",
            initial={
                **(billing.get("address") or {}),
                "phone": _national((billing.get("address") or {}).get("phone", "")),
            },
        ),
        "review": ReviewForm(),
    }


def _national(phone):
    """+919876543210 as 98765 43210, for a form's box."""
    return (
        f"{phone[3:8]} {phone[8:]}"
        if phone and phone.startswith("+91") and len(phone) == 13
        else phone or ""
    )


def _step_summary(step, state, user):
    saved = state.saved
    if step == "contact" and saved.get("contact"):
        return [user.email, _national(saved["contact"]["phone"])]
    if step == "address" and state.address:
        return [", ".join(address_lines(state.address)), _national(state.address["phone"])]
    if step == "delivery" and state.quote and state.quote.served:
        return ["Home delivery", inr(state.quote.charge)]
    if step == "billing" and saved.get("billing"):
        billing = saved["billing"]
        lines = (
            ["Same as delivery address"]
            if billing["same"]
            else [", ".join(address_lines(billing["address"]))]
        )
        if billing.get("gstin"):
            lines.append(f"GSTIN {billing['gstin']}, {billing['company_name']}")
        return lines
    return []


def _line(current, last="Review and pay") -> dict:
    """The step line in the navy band (orders/_line.html): the steps before the current one
    done, and how far along the line is (0 to 1). The payment page calls the last step "Pay"."""
    at = co.STEPS.index(current)
    titles = {**co.TITLES, "review": last}
    return {
        "steps": [
            {
                "number": index + 1,
                "title": titles[key],
                "state": "done" if index < at else "now" if index == at else "next",
            }
            for index, key in enumerate(co.STEPS)
        ],
        "share": f"{at / (len(co.STEPS) - 1):g}",
        "number": at + 1,
        "title": titles[current],
    }


def _crumbs(*names) -> list[dict]:
    """The band's breadcrumb; the last name is the page itself."""
    urls = {"Home": "home", "Cart": "cart:cart", "Checkout": "orders:checkout"}
    urls[HISTORY] = "orders:history"
    return [
        {"label": name, "url": "" if name == names[-1] else reverse(urls[name])} for name in names
    ]


def _context(request, state, forms=None, message=None):
    forms = {**_initial_forms(state, request.user), **(forms or {})}
    steps = []
    for number, key in enumerate(co.STEPS, start=1):
        steps.append(
            {
                "key": key,
                "number": number,
                "title": co.TITLES[key],
                "done": state.done[key],
                "open": state.open == key,
                "reached": key == state.open or state.done[key],
                "summary": _step_summary(key, state, request.user),
                "button": co.BUTTONS.get(key, ""),
            }
        )
    return {
        "steps": steps,
        "line": _line(state.open),
        "crumbs": _crumbs("Home", "Cart", "Checkout"),
        "open": state.open,
        "forms": forms,
        "lines": _line_views(state.lines),
        **_money(state),
        "review": _review(state),
        "contact_us": CONTACT_US,
        "made_to_order_note": MADE_TO_ORDER,
        "made_to_order_names": [
            line.page.product.name for line in state.lines if line.variant.made_to_order
        ],
        "seller_state": state_name(settings.SELLER_STATE_CODE),
        "not_served": SAMPLE_NOT_SERVED,
        "message": message,
        "dropped": state.dropped,
        "failed": PAYMENT_FAILED if state.saved.get("failed") else "",
        "failed_help": PAYMENT_FAILED_HELP,
        "can_pay": sample.enabled(),
        "pay_not_ready": PAYMENT_NOT_READY,
        "user": request.user,
    }


def _money(state) -> dict:
    """What orders/_totals.html needs, from the checkout's state."""
    numbers = state.numbers
    return {
        "n": numbers,
        "item_count": numbers["item_count"],
        "coupon": numbers["coupon"],
        "delivery_sample": numbers["delivery_sample"],
        "has_address": numbers["has_address"],
        "state_name": state_name(numbers["state"]),
        "intra_state": numbers["state"] == settings.SELLER_STATE_CODE,
        "delivery_address": state.address,
        "quote": state.quote,
        "quote_error": state.quote_error,
    }


def _review(state) -> dict:
    saved = state.saved
    if not state.ready_to_pay:
        return {}
    billing = saved["billing"]
    return {
        "shipping": address_lines(saved["address"]),
        "shipping_phone": _national(saved["address"]["phone"]),
        "billing": None if billing["same"] else address_lines(billing["address"]),
        "billing_phone": "" if billing["same"] else _national(billing["address"]["phone"]),
        "gstin": billing.get("gstin", ""),
        "company_name": billing.get("company_name", ""),
        "contact_phone": _national(saved["contact"]["phone"]),
    }


def _line_views(lines):
    from cart.views import line_views

    return line_views(lines)


def _render(request, state, forms=None, message=None, status_code=200):
    if _wants_json(request) and session_cart.has_changes(request.session):
        # The cart changed by itself (a product sold out): load the page again, which says so.
        return JsonResponse({"ok": False, "redirect": reverse("orders:checkout")})
    context = _context(request, state, forms, message)
    if _wants_json(request):
        part = lambda name: render_to_string(f"orders/{name}.html", context, request=request)  # noqa: E731
        return JsonResponse(
            {
                "ok": not forms or not any(f.errors for f in forms.values() if f is not None),
                "open": state.open,
                "line": part("_line"),
                "steps": part("_steps"),
                "summary": part("_summary_body"),
                "mini": part("_mini_summary_head"),
                "bar": part("_bar"),
            },
            status=status_code,
        )
    context["changes"] = session_cart.take_changes(request.session)
    return render(request, "orders/checkout.html", context, status=status_code)


@private_page
@require_http_methods(["GET", "HEAD", "POST"])
@needs_policies
def checkout(request):
    """/checkout/ (PRD page 12). An empty cart goes to the cart. A visitor who is not logged in
    sees "Log in or create an account to check out" (CHK-01, D4), which opens the log in
    pop-up with next=/checkout/. The steps open in turn; ?edit=<step> opens a completed step.
    Each step's form posts here (step=<name>): without JavaScript the page reloads at the next
    step; static/js/checkout.js sends it in the background and gets the steps, the summary and
    the phone's bar back as HTML."""
    session = request.session
    if not session_cart.lines(session):
        if _wants_json(request):
            return JsonResponse({"ok": False, "redirect": reverse("cart:cart")})
        return redirect("cart:cart")
    if not request.user.is_authenticated:
        if request.method == "POST":
            return redirect(_login_url())
        state = co.current(session)
        context = _context_logged_out(request, state)
        context["changes"] = session_cart.take_changes(session)
        return render(request, "orders/checkout.html", context)
    if request.method == "POST":
        return _post_step(request)
    state = co.current(session, edit=request.GET.get("edit", ""))
    return _render(request, state)


def _context_logged_out(request, state):
    return {
        "logged_out": True,
        "crumbs": _crumbs("Home", "Cart", "Checkout"),
        "login_url": _login_url(),
        "register_url": _login_url("accounts:register"),
        "lines": _line_views(state.lines),
        **_money(state),
        "dropped": state.dropped,
    }


def _post_step(request):
    session = request.session
    post = request.POST
    step = post.get("step", "")
    before = co.current(session)
    saved = dict(before.saved)
    reachable = (
        step == before.open
        or before.done.get(step)
        or (step in co.STEPS and all(before.done[s] for s in co.STEPS[: co.STEPS.index(step)]))
    )
    if step not in co.STEPS or not reachable:
        if _wants_json(request):
            return _render(request, before)
        return redirect(_checkout_url(before.open))

    forms, message = {}, None
    if step == "contact":
        form = ContactForm(post)
        forms["contact"] = form
        if form.is_valid():
            saved["contact"] = {"phone": form.cleaned_data["phone"]}
    elif step == "address":
        form = AddressForm(post)
        forms["address"] = form
        if form.is_valid():
            new = {key: str(value).strip() for key, value in form.cleaned_data.items()}
            if new != saved.get("address"):
                saved.pop("delivery", None)
                saved.pop("agreed", None)
            saved["address"] = new
    elif step == "delivery":
        if before.quote and before.quote.served:
            saved["delivery"] = True
        else:
            message = {
                "kind": "error",
                "text": before.quote_error or "We can't deliver this order.",
            }
    elif step == "billing":
        form = BillingForm(post)
        same = post.get("same_as_delivery") == "on"
        address_form = AddressForm(post, prefix="billing") if not same else None
        forms["billing"] = form
        if address_form is not None:
            forms["billing_address"] = address_form
        if form.is_valid() and (address_form is None or address_form.is_valid()):
            saved["billing"] = {
                "same": same,
                "address": None
                if same
                else {k: str(v).strip() for k, v in address_form.cleaned_data.items()},
                "gstin": form.cleaned_data["gstin"],
                "company_name": form.cleaned_data["company_name"].strip()
                if form.cleaned_data["gstin"]
                else "",
            }
    elif step == "review":
        form = ReviewForm(post)
        forms["review"] = form
        saved.pop("failed", None)
        if not sample.enabled():
            message = {"kind": "error", "text": PAYMENT_NOT_READY}
        elif form.is_valid() and before.ready_to_pay:
            saved["agreed"] = True
            co.save(session, saved)
            if _wants_json(request):
                return JsonResponse({"ok": True, "redirect": reverse("orders:pay")})
            return redirect("orders:pay")

    invalid = any(f.errors for f in forms.values()) or message
    co.save(session, saved)
    if invalid:
        state = co.current(session, edit=step)
        return _render(request, state, forms, message, status_code=200)
    state = co.current(session)
    if _wants_json(request):
        return _render(request, state)
    return redirect(_checkout_url(state.open))


# ---------- Sample payment ----------


@private_page
@require_http_methods(["GET", "HEAD", "POST"])
@needs_policies
def pay(request):
    """/checkout/pay/: the sample payment page (sample mode only), after the review step with
    the terms ticked. "Pay (sample)" places a sample order, empties the cart (CHK-09: once
    paid) and opens the confirmation; "Payment failed (sample)" shows this page again with the
    failed message, the cart kept and the terms still agreed, so the customer can try again
    (PAY-08). The way to pay chosen is kept for the sample order only.
    S3: /checkout/pay/<order-uuid>/ with Razorpay instead, which reports the method itself."""
    session = request.session
    if not request.user.is_authenticated:
        return redirect(_login_url())
    if not session_cart.lines(session):
        return redirect("cart:cart")
    state = co.current(session)
    if not sample.enabled() or not state.ready_to_pay or not state.saved.get("agreed"):
        return redirect(_checkout_url(state.open))
    if request.method == "POST":
        saved = dict(state.saved)
        method = request.POST.get("method", "")
        method = method if method in sample.METHODS else ""
        if request.POST.get("outcome") == "paid":
            order = sample.place(request, state, method)
            session_cart.clear(session)
            co.clear(session)
            session[JUST_PLACED] = order["uuid"]
            return redirect(order_url(order["uuid"]))
        saved["failed"] = True
        saved["method"] = method
        co.save(session, saved)
        return redirect(reverse("orders:pay") + "#failed")
    return render(request, "orders/pay.html", _pay_context(state))


def _pay_context(state) -> dict:
    return {
        "lines": _line_views(state.lines),
        **_money(state),
        "line": _line("review", last="Pay"),
        "crumbs": _crumbs("Cart", "Checkout", "Payment"),
        "methods": sample.METHODS,
        "method": state.saved.get("method") or next(iter(sample.METHODS)),
        "failed": PAYMENT_FAILED if state.saved.get("failed") else "",
        "failed_help": PAYMENT_FAILED_HELP,
    }


# ---------- Order history ----------


PER_PAGE = 10
THUMBNAILS = 3  # then a "+N" tile
NAMES = 2  # then "and N more"


def _type_icon(category) -> str:
    """Only the five launch categories have one."""
    return f"type-{category}" if category in CATEGORIES else "box"


def _history_card(order, products) -> dict:
    """One order for orders/_history_card.html. products: orders.sample.products(); a product no
    longer in the shop keeps its tile, without a picture or a name."""
    found = [products.get(item["sku"]) for item in order["items"]]
    names = [session_cart.describe(*product[:2]) for product in found if product][:NAMES]
    steps = [] if order["status"] in status.FINISHED else status.timeline(order)["steps"]
    now = next((n for n, step in enumerate(steps) if step["state"] == "current"), 0)
    return {
        "uuid": order["uuid"],
        "number": order["number"],
        "sample": order["sample"],
        "placed_at": status.india_time(order["placed_at"]),
        "thumbnails": [
            {
                "image": session_cart.line_picture(*product[:2]),
                "icon": _type_icon(product[0].product.category),
            }
            if product
            else {"image": None, "icon": "box"}
            for product in found[:THUMBNAILS]
        ],
        "more_thumbnails": max(0, len(found) - THUMBNAILS),
        "names": names,
        "more_names": len(found) - len(names) if names else 0,
        "item_count": order["item_count"],
        "total": sample.amounts(order)["total"],
        "badge": status.badge(order),
        "steps": steps,
        "share": f"{now / (len(steps) - 1):g}" if steps else "",
        "step_now": {"number": now + 1, "label": steps[now]["label"]} if steps else None,
        "dispatched_at": status.happened_at("dispatched", order),
        "delivered_at": status.happened_at("delivered", order),
        # No token: the owner is signed in (_open_order), and the address works for nobody else.
        # S3 adds "Complete payment" while the payment is pending (PRD PAY-12).
        "url": reverse("orders:order", args=[order["uuid"]]),
    }


@private_page
@login_required
@require_http_methods(["GET", "HEAD"])
def history(request):
    """/accounts/orders/ (docs/DESIGN.md §8.17): the signed-in customer's own orders and nobody
    else's (PRD ACC-07), newest first, 10 a page. Sample mode: their sample orders. Otherwise
    nobody has orders yet, so the page says so. S3: Order.objects.filter(user=request.user)."""
    request.session.pop(JUST_PLACED, None)  # an order opened from here is never "just placed"
    page = Paginator(sample.history(request.session, request.user), PER_PAGE).get_page(
        request.GET.get("page")
    )
    products = sample.products({item["sku"] for order in page for item in order["items"]})
    return render(
        request,
        "orders/history.html",
        {
            "page": page,
            "cards": [_history_card(order, products) for order in page],
            "crumbs": _crumbs("Home", HISTORY),
            "band_image": picture("dining.jpg"),
        },
    )


# ---------- The order page: confirmation and tracking result ----------


def _order_context(order):
    items = []
    found = sample.products([item["sku"] for item in order["items"]])
    for item in order["items"]:
        if item["sku"] not in found:
            continue
        page, variant, url = found[item["sku"]]
        items.append(
            {
                "name": page.product.name,
                "label": variant.label,
                "material": page.product.material,
                "sku": variant.sku,
                "quantity": item["quantity"],
                "line_total": sample.amounts({"numbers": {"x": item["line_total"]}})["x"],
                "made_to_order": variant.made_to_order,
                "image": session_cart.line_picture(page, variant),
                "url": url,
            }
        )
    shipping = order["shipping"]
    billing = order["billing"]
    return {
        "order": order,
        "items": items,
        "n": sample.amounts(order),
        "item_count": order["item_count"],
        "coupon": order["coupon"],
        "state_name": state_name(order["state"]),
        "intra_state": order["state"] == settings.SELLER_STATE_CODE,
        "delivery_sample": order["delivery_sample"],
        "placed_at": status.india_time(order["placed_at"]),
        "shipping_lines": address_lines(shipping),
        "shipping_phone": status.mask_phone(shipping["phone"]),
        "billing_lines": address_lines(billing) if billing else None,
        "billing_phone": status.mask_phone(billing["phone"]) if billing else "",
        "timeline": status.timeline(order),
        "status_label": status.current_label(order),
        "headline": status.headline(order),
        "paid": status.happened_at("confirmed", order) is not None,
        "dispatched_at": status.happened_at("dispatched", order),
        "method_label": sample.METHODS.get(order.get("method"), ""),
        "processing_label": status.processing_label(order["made_to_order"]),
        "made_to_order_note": MADE_TO_ORDER,
    }


def _owns(user, order) -> bool:
    return user.is_authenticated and order.get("user_id") == user.pk


def _open_order(request, order_id) -> dict | None:
    """The order this visitor may open: any order with its valid signed link, or their own when
    signed in, with or without one. None for everything else, without saying why."""
    found = sample.find(request.session, order_id, request.user)
    if found and (token_ok(order_id, request.GET.get("t")) or _owns(request.user, found)):
        return found
    return None


def _just_placed(request, order_id) -> bool:
    """True once, for the order that the payment step has just placed in this session."""
    if request.method != "GET" or request.session.get(JUST_PLACED) != str(order_id):
        return False
    del request.session[JUST_PLACED]
    return True


@private_page
@require_http_methods(["GET", "HEAD"])
def order(request, order_id):
    """/order/<uuid>/?t=<token> (docs/DESIGN.md §8.10, §8.11): the order page, the same for every
    status. Straight after the payment, once, it is the "Thank you" confirmation; with
    view=status it is the tracking result. The signed-in owner needs no token. For everyone else
    a missing, changed or expired token, someone else's order or an unknown one gets the same
    404 page with a link to tracking."""
    found = _open_order(request, order_id)
    if found is None:
        return render(request, "orders/link_problem.html", status=404)
    context = _order_context(found)
    context["status_view"] = request.GET.get("view") == "status"
    context["track_url"] = order_url(found["uuid"], status=True)
    context["help_url"] = f"{reverse('content:contact')}?{urlencode({'order': found['number']})}"
    if context["status_view"]:
        # The tracking form again, for another order. The phone or email is never filled in.
        context["form"] = TrackForm(initial={"number": found["number"]})
        context["hero_image"] = picture("showroom.jpg")
    elif _just_placed(request, found["uuid"]):
        context["just_placed"] = True
        context["hero_image"] = picture("living.jpg")
    else:
        if found["status"] == "pending_payment":
            context["headline"] = PENDING
        mine = _owns(request.user, found)
        context["crumbs"] = _crumbs("Home", HISTORY, ORDER) if mine else _crumbs("Home", ORDER)
        context["title"] = ORDER
        context["band_image"] = picture("dining.jpg")
    return render(request, "orders/order.html", context)


# ---------- Track your order ----------


@private_page
@require_http_methods(["GET", "HEAD", "POST"])
def track(request):
    """/track/: order number and the phone or email used. Any mismatch gets the same message.
    5 failed tries per IP address in 15 minutes (accounts.ratelimit, with its X-Real-IP rule).
    A match goes to the order's status page by its signed link, so the phone never shows in
    the address bar."""
    message = ""
    if request.method == "POST":
        form = TrackForm(request.POST)
        ip = ratelimit.client_ip(request)
        if ratelimit.blocked(TRACK_IP, ip):
            message = TOO_MANY
        elif form.is_valid():
            found = sample.lookup(
                request.session,
                form.cleaned_data["number"],
                form.cleaned_data["contact"],
                request.user,
            )
            if found:
                return redirect(order_url(found["uuid"], status=True))
            ratelimit.hit(TRACK_IP, ip)
            message = NOT_FOUND
    else:
        form = TrackForm(initial={"number": request.GET.get("number", "")})
    return render(
        request,
        "orders/track.html",
        {
            "form": form,
            "message": message,
            "message_help": NOT_FOUND_HELP if message == NOT_FOUND else "",
            "hero_image": picture("showroom.jpg"),
        },
    )
