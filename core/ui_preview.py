"""Sample data for the /ui/ component preview (DEBUG only). Nothing here is real data."""

from decimal import Decimal
from types import SimpleNamespace

from django import forms
from django.contrib import messages
from django.contrib.messages.storage.base import Message
from django.core.paginator import Paginator
from django.urls import reverse

from core.models import SiteSettings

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
    return [
        {
            "name": "Two-door steel wardrobe",
            "price": Decimal("18499"),
            "mrp": Decimal("22999"),
            "status": "in_stock",
        },
        {
            "name": LONG_NAME,
            "price": Decimal("124999"),
            "mrp": Decimal("149999"),
            "status": "made_to_order",
            "lead_days": 21,
        },
        {"name": "Teak dining chair", "price": Decimal("1499.50"), "status": "out_of_stock"},
        {
            "name": "Single-seat sofa",
            "price": Decimal("12500"),
            "mrp": Decimal("12500"),
            "status": "made_to_order",
            "lead_days": 1,
        },
    ]


def sample_panels():
    shop = "catalog:category"
    return [
        {"name": "Steel furniture", "url": reverse(shop, args=["steel"])},
        {"name": "Wooden furniture", "url": reverse(shop, args=["wooden"])},
        {"name": "Sofas", "url": reverse(shop, args=["sofas"])},
        {"name": "Kids furniture", "url": reverse(shop, args=["kids"])},
        {"name": "Accessories", "url": reverse(shop, args=["accessories"])},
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
        whatsapp_number="+910000000000",
        email="hello@example.com",
        facebook_url="https://example.com/facebook",
        instagram_url="https://example.com/instagram",
        youtube_url="https://example.com/youtube",
    )


def preview_context(request):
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
        "sample_messages": [
            Message(messages.SUCCESS, "Added to your cart."),
            Message(
                messages.ERROR, "We couldn't save your address. Check the fields marked below."
            ),
            Message(messages.INFO, "Prices include GST."),
            Message(messages.WARNING, "Only 2 left. Warnings use the information style."),
        ],
        "signed_in_user": SimpleNamespace(is_authenticated=True),
        "signed_out_user": SimpleNamespace(is_authenticated=False),
        "filled_settings": sample_site_settings(),
        "empty_settings": SiteSettings(),
        "colours": [
            ("navy", "#223A52"),
            ("amber", "#FFAF22"),
            ("ink", "#16283A"),
            ("muted", "#5B6875"),
            ("panel", "#EEF1F4"),
            ("line", "#D3DAE1"),
            ("white", "#FFFFFF"),
            ("success", "#1E7A46"),
            ("error", "#B3261E"),
        ],
    }
