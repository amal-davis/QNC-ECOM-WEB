"""Checkout and tracking forms (PRD CHK-04, CHK-05; docs/DESIGN.md §8.9 and §8.11). Plain
forms, no models: AddressForm is reusable and matches accounts.Address (DATA_MODEL.md section 3)
field for field, so S3's address book can use it."""

import re

from django import forms

from accounts.forms import PHONE_ERROR, PHONE_HELP, normalise_phone
from core.models import gstin_error
from core.states import STATE_CHOICES, STATES

PIN_ERROR = "Enter a 6-digit PIN code, such as 682001. It doesn't start with 0."
STATE_ERROR = "Choose a state."
GSTIN_STATE_ERROR = "A GSTIN starts with a state code, such as 32 for Kerala."
TERMS_ERROR = "Tick the box to agree to the Terms, Refund and Shipping policies."


def _text(label, autocomplete, max_length=200, required=True, message="", **attrs):
    return forms.CharField(
        label=label,
        max_length=max_length,
        required=required,
        widget=forms.TextInput(attrs={"autocomplete": autocomplete, **attrs}),
        error_messages={"required": message or f"Enter your {label.lower()}."},
    )


def _phone_field(label="Mobile number"):
    return forms.CharField(
        label=label,
        max_length=20,
        help_text=PHONE_HELP,
        widget=forms.TextInput(attrs={"autocomplete": "tel-national", "inputmode": "tel"}),
        error_messages={"required": "Enter a mobile number."},
    )


def _clean_phone(value):
    phone = normalise_phone(value)
    if phone is None:
        raise forms.ValidationError(PHONE_ERROR)
    return phone


class ContactForm(forms.Form):
    """Step 1. The email is the account's own (CHK-01: checkout needs an account; DATA_MODEL:
    the order's contact email is copied from the user), so only the phone is asked, with the
    same rules as register."""

    phone = _phone_field()

    def clean_phone(self):
        return _clean_phone(self.cleaned_data["phone"])


class AddressForm(forms.Form):
    """An Indian delivery or billing address: who receives it, their phone, PIN code (6 digits,
    not starting with 0), house or building, street or area, landmark (optional), city and
    state (core.states). Reusable: checkout uses it twice (billing with prefix "billing")."""

    name = _text("Full name", "name", max_length=150, message="Enter the full name.")
    phone = _phone_field()
    pincode = forms.CharField(
        label="PIN code",
        max_length=7,
        widget=forms.TextInput(
            attrs={"autocomplete": "postal-code", "inputmode": "numeric", "maxlength": 7}
        ),
        error_messages={"required": "Enter the PIN code."},
    )
    line1 = _text("House or building", "address-line1", message="Enter the house or building.")
    line2 = _text("Street or area", "address-line2", message="Enter the street or area.")
    landmark = _text("Landmark (optional)", "off", required=False)
    city = _text("City or town", "address-level2", max_length=80, message="Enter the city or town.")
    state_code = forms.ChoiceField(
        label="State",
        choices=[("", "Choose a state"), *STATE_CHOICES],
        widget=forms.Select(attrs={"autocomplete": "address-level1"}),
        error_messages={"required": STATE_ERROR, "invalid_choice": STATE_ERROR},
    )

    def clean_phone(self):
        return _clean_phone(self.cleaned_data["phone"])

    def clean_pincode(self):
        pincode = re.sub(r"\s", "", self.cleaned_data["pincode"])
        if not re.fullmatch(r"[1-9]\d{5}", pincode):
            raise forms.ValidationError(PIN_ERROR)
        return pincode


def address_lines(address: dict) -> list[str]:
    """An address as the lines a page shows (without the phone)."""
    lines = [address["name"], address["line1"], address["line2"]]
    if address.get("landmark"):
        lines.append(f"Near {address['landmark']}")
    lines.append(f"{address['city']} {address['pincode']}")
    lines.append(STATES.get(address["state_code"], ""))
    return lines


class BillingForm(forms.Form):
    """Step 4: "Same as delivery address" (ticked at first; unticked, checkout also checks an
    AddressForm with prefix "billing"), and an optional GSTIN with the business name for a
    business invoice (CHK-04)."""

    same_as_delivery = forms.BooleanField(
        label="Same as delivery address", required=False, initial=True
    )
    gstin = forms.CharField(
        label="GSTIN",
        max_length=20,
        required=False,
        help_text="15 characters, such as 32ABCDE1234F1Z5.",
        widget=forms.TextInput(attrs={"autocomplete": "off", "autocapitalize": "characters"}),
    )
    company_name = forms.CharField(
        label="Business name",
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={"autocomplete": "organization"}),
    )

    def clean_gstin(self):
        gstin = re.sub(r"\s", "", self.cleaned_data["gstin"]).upper()
        if not gstin:
            return ""
        problem = gstin_error(gstin)
        if problem:
            raise forms.ValidationError(problem)
        if gstin[:2] not in STATES:
            raise forms.ValidationError(GSTIN_STATE_ERROR)
        return gstin

    def clean(self):
        cleaned = super().clean()
        gstin, company = cleaned.get("gstin"), (cleaned.get("company_name") or "").strip()
        if gstin and not company:
            self.add_error("company_name", "Enter the business name for the invoice.")
        if company and not gstin and not self.errors.get("gstin"):
            self.add_error("gstin", "Enter the GSTIN, or leave the business name empty.")
        return cleaned


class ReviewForm(forms.Form):
    """Step 5: the terms box, never ticked for the customer."""

    agree = forms.BooleanField(
        label="I agree to the Terms, Refund and Shipping policies",
        error_messages={"required": TERMS_ERROR},
    )


class TrackForm(forms.Form):
    """/track/: the order number as the customer sees it, and the phone or email used."""

    number = forms.CharField(
        label="Order number",
        max_length=40,
        help_text="As in your order email, such as ORD/26-27/00001.",
        widget=forms.TextInput(attrs={"autocomplete": "off", "autocapitalize": "characters"}),
        error_messages={"required": "Enter your order number."},
    )
    contact = forms.CharField(
        label="Phone or email used for the order",
        max_length=254,
        widget=forms.TextInput(attrs={"autocomplete": "email"}),
        error_messages={"required": "Enter the phone number or email used for the order."},
    )
