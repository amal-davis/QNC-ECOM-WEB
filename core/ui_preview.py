"""Sample data for the /ui/ component preview (DEBUG only). Nothing here is real data."""

from decimal import Decimal
from types import SimpleNamespace

from django import forms
from django.contrib import messages
from django.contrib.messages.storage.base import Message
from django.core.paginator import Paginator
from django.urls import reverse

from core import home_sample
from core.models import SiteSettings
from core.plan_scene import plan_scene

LONG_NAME = (
    "Three-door steel wardrobe with full-length mirror, locker, hanging rail and four "
    "adjustable shelves, powder-coated ivory finish"
)


class PreviewForm(forms.Form):
    full_name = forms.CharField(label="Full name", help_text="As it should appear on the invoice.")
    city = forms.ChoiceField(
        label="City",
        choices=[("", "Choose a city"), ("kochi", "Kochi"), ("thrissur", "Thrissur")],
    )
    message = forms.CharField(
        label="Message",
        widget=forms.Textarea(attrs={"rows": 4}),
        required=False,
        help_text="Tell us the room size if you know it.",
    )
    accept = forms.BooleanField(
        label="I agree to be contacted about this enquiry",
        help_text="We use your number only for this enquiry.",
    )
    reference = forms.CharField(label="Reference number", required=False, disabled=True)


def sample_cards():
    from core.home_sample import picture

    return [
        {
            "name": "Two door steel almirah with locker",
            "price": Decimal("15299"),
            "mrp": Decimal("17999"),
            "status": "in_stock",
            "image": picture("p_almirah.jpg"),
        },
        {
            "name": LONG_NAME,
            "price": Decimal("124999"),
            "mrp": Decimal("149999"),
            "status": "made_to_order",
            "lead_days": 21,
            "image": picture("p_shelf.jpg"),
        },
        {
            "name": "Teak dining chair",
            "price": Decimal("1499.50"),
            "status": "out_of_stock",
            "image": None,
        },
        {
            "name": "Single seat sofa",
            "price": Decimal("12500"),
            "mrp": Decimal("12500"),
            "status": "made_to_order",
            "lead_days": 1,
            "image": picture("p_chair.jpg"),
        },
    ]


def sample_panels():
    from core.home_sample import picture

    shop = "catalog:category"
    return [
        {"name": "Sofas", "url": reverse(shop, args=["sofas"]), "image": picture("c_sofas.jpg")},
        {
            "name": "Steel furniture",
            "url": reverse(shop, args=["steel"]),
            "image": picture("c_steel.jpg"),
        },
        {
            "name": "Wooden furniture",
            "url": reverse(shop, args=["wooden"]),
            "image": picture("c_wooden.jpg"),
        },
        {"name": "Kids", "url": reverse(shop, args=["kids"]), "image": None},
        {
            "name": "Accessories",
            "url": reverse(shop, args=["accessories"]),
            "image": picture("c_acc.jpg"),
        },
    ]


def sample_site_settings():
    """An unsaved row with placeholder contact details, to show the filled footer."""
    return SiteSettings(
        business_name="Sample business",
        legal_name="Sample business (preview only)",
        address_line1="Sample address line 1",
        address_line2="Sample address line 2",
        city="Sample city",
        district="Sample district",
        pincode="100001",
        phone="+910000000000",
        opening_hours="Sample days and hours",
        whatsapp_number="+910000000000",
        email="hello@example.com",
        facebook_url="https://example.com/facebook",
        instagram_url="https://example.com/instagram",
        youtube_url="https://example.com/youtube",
        gstin="32AAAAA0000A1ZB",
    )


def _showroom_image():
    from core.home_sample import showroom_image

    return showroom_image()


def _picture(name, alt=""):
    from core.home_sample import picture

    return picture(name, alt)


def planner_states():
    """Both states of core.planner_cta. The "on" links point inside /ui/, so no page links to
    /planner/ while the planner is off."""
    from core.planner_cta import planner_cta

    on = planner_cta(True)
    on = {**on, "nav_url": "#ui-plan-on", "button_url": "#ui-plan-on"}
    return on, planner_cta(False)


def almost_empty_settings():
    """An unsaved row with only a phone number: one contact line, the rest hidden."""
    return SiteSettings(phone="+910000000000")


def address_only_settings():
    """An unsaved row with an address and nothing else: no hours, no phone."""
    return SiteSettings(business_name="Sample business", city="Sample city", pincode="100001")


def _sample_reviews():
    from core.home_sample import sample_testimonials

    return sample_testimonials()


def _shop_sample():
    """The shop listing's parts with sample products: sofas, two product types, a price
    from ₹12,000 (not on a step) and 10% off and above."""
    from django.http import QueryDict

    from catalog import sample

    listing = sample.list_products(
        "sofas",
        None,
        QueryDict("type=3-seater&type=l-shaped&price=12000-&discount=10&sort=price_asc"),
    )
    return {
        "listing": listing,
        "cards": list(listing.page.object_list)[:4],
        "sorts": sample.SORTS,
        "sort_links": [
            {"label": label, "url": "#ui-shop", "current": value == "price_asc"}
            for value, label in sample.SORTS
        ],
        "sort_label": "Price low to high",
        "keep_filters": listing.keep,
        "other_categories": [
            {"label": label, "url": "#ui-shop"} for slug, label in sample.top_links()
        ],
    }


def _cart_sample():
    """The cart page's parts: the sample cart with SAMPLE10 applied, a removed line's
    notice, the message and lit line after an add, a refused add, a refused code's message,
    and the empty cart's picks (featured products)."""
    from cart.session_cart import sample_lines
    from cart.views import page_context, picks, summary

    lines = sample_lines()
    context = page_context(lines, summary(lines, "SAMPLE10"))
    context["refused"] = {"kind": "error", "text": "This code isn't valid."}
    context["empty_picks"] = picks([])
    sofa = lines[2]
    context["notice"] = {
        "kind": "success",
        "text": f"{sofa.page.product.name} added to your cart.",
        "sku": sofa.variant.sku,
    }
    context["added_sku"] = sofa.variant.sku
    context["refused_notice"] = {
        "kind": "error",
        "text": "Sorry, Brass floor lamp with fabric shade is out of stock, so it was not added.",
        "sku": "",
    }
    context["removed_sample"] = {
        "sku": "",
        "quantity": 1,
        "position": 2,
        "name": "Five tier open bookshelf",
    }
    return context


def _account_sample():
    """The account forms (docs/DESIGN.md §8.8), each with its own field ids: log in, log in
    after a wrong password, register with errors, reset, and the new password form."""
    from django.forms.utils import ErrorDict

    from accounts.forms import WRONG, LoginForm, NewPasswordForm, RegisterForm, ResetForm
    from accounts.models import User

    wrong = LoginForm(data={"username": "name@example.com"}, auto_id="ui-wrong-%s")
    wrong._errors, wrong.cleaned_data = ErrorDict(), {}
    wrong.add_error(None, WRONG)
    register = RegisterForm(
        data={"full_name": "Asha Menon", "email": "asha@", "phone": "12345", "password": "1234"},
        auto_id="ui-register-%s",
    )
    register.is_valid()
    return {
        "login": LoginForm(auto_id="ui-login-%s"),
        "wrong": wrong,
        "register": register,
        "reset": ResetForm(auto_id="ui-reset-%s"),
        "new_password": NewPasswordForm(User(email="name@example.com"), auto_id="ui-new-%s"),
    }


def _checkout_sample(request):
    """Checkout, sample payment, the order page and tracking (docs/DESIGN.md §8.9 to §8.11),
    each part rendered with the views' own context builders, on a dict standing in for the
    session. Each step's body is shown once, with its own field ids."""
    from django.template.loader import render_to_string
    from django.utils.safestring import mark_safe

    from cart.session_cart import sample_lines
    from core.home_sample import picture
    from orders import checkout as co
    from orders import sample, status
    from orders import views as order_views
    from orders.forms import AddressForm, BillingForm, ReviewForm, TrackForm
    from orders.links import order_url

    user = SimpleNamespace(
        is_authenticated=True, email="asha@example.com", first_name="Asha Menon", phone=""
    )
    fake = SimpleNamespace(user=user)
    kerala = {
        "name": "Asha Menon",
        "phone": "+919876543210",
        "pincode": "682017",
        "line1": "12/406, Sree Nilayam",
        "line2": "Kaloor Kadavanthra Road",
        "landmark": "Opposite the public library",
        "city": "Kochi",
        "state_code": "32",
    }
    karnataka = dict(kerala, city="Bengaluru", pincode="560038", state_code="29", landmark="")
    items = [[line.variant.sku, line.quantity] for line in sample_lines()]
    items.append([sample._line("l-shaped-fabric-sofa-beige", "STD", 1).variant.sku, 1])
    contact = {"phone": "+919876543210"}
    billing = {"same": True, "address": None, "gstin": "", "company_name": ""}

    def session(coupon="", **saved):
        return {"cart": {"items": items, "opened": True, "coupon": coupon}, "checkout": saved}

    def part(name, state, forms=None, **extra):
        context = order_views._context(fake, state, forms)
        step = next(s for s in context["steps"] if s["key"] == state.open)
        context.update(step=step, user=user, **extra)
        return mark_safe(render_to_string(f"orders/{name}.html", context, request=request))

    # Step 2 open, with a PIN code starting with 0 and no state.
    address = AddressForm(
        data={**kerala, "phone": "98765 43210", "pincode": "012345", "state_code": ""},
        auto_id="ui-co-address-%s",
    )
    address.is_valid()
    at_address = co.current(session(contact=contact), edit="address")
    delivery = co.current(session("SAMPLE10", contact=contact, address=kerala))
    refused = co.current(session(contact=contact, address=dict(kerala, state_code="31")))
    bill = BillingForm(
        data={"gstin": "27AAPFU0939F1ZW", "company_name": ""}, auto_id="ui-co-billing-%s"
    )
    bill.is_valid()
    bill_address = AddressForm(data=karnataka, prefix="billing", auto_id="ui-co-billaddr-%s")
    bill_address.is_valid()
    at_billing = co.current(
        session(contact=contact, address=karnataka, delivery=True), edit="billing"
    )
    review_saved = {
        "contact": contact,
        "address": kerala,
        "delivery": True,
        "billing": {**billing, "gstin": "27AAPFU0939F1ZV", "company_name": "Menon Interiors"},
        "failed": True,
    }
    at_review = co.current(session("SAMPLE10", **review_saved))
    review_form = ReviewForm(data={}, auto_id="ui-co-review-%s")
    review_form.is_valid()
    before_address = co.current(session(contact=contact))
    review_context = order_views._context(fake, at_review)

    def order_part(name, order, oid):
        context = order_views._order_context(order)
        context.update(
            oid=oid,
            hl="h4",
            hl2="h4",
            hl3="h5",
            hero_image=picture("living.jpg"),
            track_url=order_url(order["uuid"], status=True),
            help_url=reverse("content:contact") + "?order=" + order["number"],
        )
        return mark_safe(render_to_string(f"orders/{name}.html", context, request=request))

    fixed = sample.fixed_orders()
    track_form = TrackForm(
        data={"number": "SAMPLE-ORD/26-27/00099", "contact": "98765 43210"},
        auto_id="ui-track-%s",
    )
    track_form.is_valid()
    cancelled = {
        **fixed[2],
        "status": "cancelled",
        "courier": "",
        "tracking_number": "",
        "events": [
            {"status": "confirmed", "at": "2026-11-20T11:00:00+05:30"},
            {"status": "cancelled", "at": "2026-11-21T11:00:00+05:30"},
        ],
    }
    return {
        "band": mark_safe(
            render_to_string(
                "orders/_band.html",
                {
                    "title": "Checkout",
                    "hl": "h4",
                    "crumbs": review_context["crumbs"],
                    "line": order_views._line("address"),
                },
                request=request,
            )
        ),
        "steps": mark_safe(
            render_to_string(
                "orders/_steps.html",
                order_views._context(fake, at_address, {"address": address}),
                request=request,
            )
        ),
        "delivery": part("_step_delivery", delivery),
        "refused": part("_step_delivery", refused),
        "billing": part(
            "_step_billing", at_billing, {"billing": bill, "billing_address": bill_address}
        ),
        "review": part("_step_review", at_review, {"review": review_form}),
        "summary_kerala": part("_summary_body", at_review),
        "summary_igst": part("_summary_body", at_billing),
        "summary_before": part("_summary_body", before_address),
        "mini": part("_mini_summary_head", at_review),
        "bar": part("_bar", at_review, static=True),
        "login": mark_safe(
            render_to_string(
                "orders/_login.html",
                {
                    "login_url": order_views._login_url(),
                    "register_url": order_views._login_url("accounts:register"),
                },
                request=request,
            )
        ),
        "pay": mark_safe(
            render_to_string(
                "orders/_pay_panel.html",
                {**order_views._pay_context(at_review), "pid": "ui-", "hl": "h4"},
                request=request,
            )
        ),
        "confirmation": order_part("_placed", fixed[0], "ui-done-"),
        "status": order_part("_tracked", fixed[1], "ui-status-"),
        "status_made": order_part("_tracked", fixed[0], "ui-made-"),
        "status_cancelled": order_part("_tracked", cancelled, "ui-cancelled-"),
        "track": mark_safe(
            render_to_string(
                "orders/_track_hero.html",
                {
                    "form": track_form,
                    "hero_image": picture("showroom.jpg"),
                    "tid": "ui-",
                    "hl": "h4",
                },
                request=request,
            )
        ),
        "not_found": mark_safe(
            render_to_string(
                "orders/_problem.html",
                {
                    "message": order_views.NOT_FOUND,
                    "message_help": order_views.NOT_FOUND_HELP,
                    "hl2": "h4",
                },
                request=request,
            )
        ),
        "samples": [
            {
                "number": order["number"],
                "phone": order_views._national(order["phone"]),
                "email": order["email"],
                "status": status.current_label(order),
                "url": order_url(order["uuid"], status=True),
            }
            for order in fixed
        ],
    }


def preview_context(request):
    from catalog.sample import SampleShop
    from catalog.views import product_context

    # Its own auto_id, so its field ids differ from the empty form's on the same page.
    bound = PreviewForm(
        data={"full_name": "", "city": "", "message": LONG_NAME}, auto_id="invalid_%s"
    )
    bound.is_valid()
    paginator = Paginator(range(200), 10)
    return {
        "form": PreviewForm(),
        "bound_form": bound,
        "cards": sample_cards(),
        "panels": sample_panels(),
        "breadcrumb": [
            {"label": "Home", "url": reverse("home")},
            {"label": "Shop all", "url": reverse("catalog:shop")},
            {"label": "Steel furniture", "url": reverse("catalog:category", args=["steel"])},
            {"label": LONG_NAME},
        ],
        "page_middle": paginator.page(7),
        "page_first": paginator.page(1),
        "page_last": paginator.page(20),
        # Shop listing: 21 a page. 189 products make 9 pages; 92 make 5.
        "page_nine_four": Paginator(range(189), 21).page(4),
        "page_nine_five": Paginator(range(189), 21).page(5),
        "shop_page": Paginator(range(92), 21).page(2),
        "sample_messages": [
            Message(messages.SUCCESS, "Added to your cart."),
            Message(
                messages.ERROR, "We couldn't save your address. Check the fields marked below."
            ),
            Message(messages.INFO, "Prices include GST."),
            Message(messages.WARNING, "Only 2 left. Warnings use the information style."),
        ],
        "signed_in_user": SimpleNamespace(is_authenticated=True, first_name="Asha Menon"),
        "signed_out_user": SimpleNamespace(is_authenticated=False),
        "filled_settings": sample_site_settings(),
        "planner_on": planner_states()[0],
        "planner_off": planner_states()[1],
        "banner_slides": home_sample.get_home_content()["slides"],
        "plan_scene": plan_scene(),
        "plan_rooms": [{"name": n, "url": "#ui-plan-navy"} for n in ("Kitchen", "Living room")],
        "sample_picture": _picture("p_sofa3.jpg", "Grey three seater fabric sofa"),
        # The product page: the almirah with its 183 cm height chosen, and a colour family.
        "product_preview": product_context(
            request, "two-door-steel-almirah-with-locker", "STL-0017-183", SampleShop()
        ),
        "colour_family": product_context(
            request, "three-seater-fabric-sofa-cream", shop=SampleShop()
        )["family"],
        "cart_preview": _cart_sample(),
        "account_preview": _account_sample(),
        "checkout_preview": _checkout_sample(request),
        "sample_tile": _picture("kitchen.jpg"),
        "empty_settings": SiteSettings(),
        "address_only_settings": address_only_settings(),
        "almost_empty_settings": almost_empty_settings(),
        "showroom_image": _showroom_image(),
        "sample_reviews": _sample_reviews(),
        "shop": _shop_sample(),
        "colours": [
            ("navy", "#223A52"),
            ("deep", "#1A2E42"),
            ("amber", "#FFAF22"),
            ("amber-hover", "#FFC04D"),
            ("ink", "#16283A"),
            ("muted", "#5B6875"),
            ("panel", "#EEF1F4"),
            ("line", "#D3DAE1"),
            ("white", "#FFFFFF"),
            ("success", "#1E7A46"),
            ("error", "#B3261E"),
            ("navy-link", "#DBE3EA"),
            ("navy-small", "#C3CED8"),
            ("navy-rule", "#3C5269"),
            ("navy-line", "#48607A"),
        ],
    }
