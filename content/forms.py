"""The Home interior enquiry form (PRD CON-07, docs/DESIGN.md section 8.12). No model until S2:
its fields match Enquiry in DATA_MODEL.md section 9."""

from django import forms

from accounts.forms import PHONE_ERROR, PHONE_HELP, normalise_phone
from content.interiors import ROOMS

CONSENT = "I agree that QNC Interior may contact me about this enquiry."
CONSENT_HELP = "We use your details only for this enquiry."
MESSAGE_MAX = 1000


class MessageField(forms.CharField):
    """A line break counts as one character, as in the browser, which sends two."""

    def to_python(self, value):
        return super().to_python(value).replace("\r\n", "\n")


class EnquiryForm(forms.Form):
    name = forms.CharField(
        label="Name",
        max_length=150,
        widget=forms.TextInput(attrs={"autocomplete": "name"}),
        error_messages={"required": "Enter your name."},
    )
    phone = forms.CharField(
        label="Mobile number",
        max_length=20,
        help_text=PHONE_HELP,
        widget=forms.TextInput(attrs={"autocomplete": "tel-national", "inputmode": "tel"}),
        error_messages={"required": "Enter a mobile number."},
    )
    area = forms.CharField(
        label="City or area",
        max_length=80,
        required=False,
        widget=forms.TextInput(attrs={"autocomplete": "address-level2"}),
    )
    email = forms.EmailField(
        label="Email",
        required=False,
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
        error_messages={"invalid": "Enter an email address, such as name@example.com."},
    )
    room = forms.ChoiceField(
        label="Room",
        required=False,
        choices=[("", "Not sure yet")] + [(room["key"], room["name"]) for room in ROOMS],
    )
    message = MessageField(
        label="Message",
        max_length=MESSAGE_MAX,
        required=False,
        help_text=f"Up to {MESSAGE_MAX:,} characters. Your room size helps.",
        widget=forms.Textarea(attrs={"rows": 5}),
    )
    consent = forms.BooleanField(
        label=CONSENT,
        help_text=CONSENT_HELP,
        error_messages={"required": "Tick the box so we may contact you."},
    )
    # The honeypot: hidden from people by _enquiry.html, so only a bot fills it in.
    website = forms.CharField(
        label="Leave this blank",
        required=False,
        widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}),
    )

    def clean_phone(self):
        phone = normalise_phone(self.cleaned_data["phone"])
        if phone is None:
            raise forms.ValidationError(PHONE_ERROR)
        return phone

    @property
    def is_spam(self) -> bool:
        return bool(self.data.get(self.add_prefix("website"), "").strip())
