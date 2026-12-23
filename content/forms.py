"""The Home interior enquiry form (PRD CON-07, docs/DESIGN.md section 8.12). No model until S2:
its fields match Enquiry in DATA_MODEL.md section 9."""

from django import forms

from accounts.forms import normalise_phone
from content.interiors import ROOMS

CONSENT = "I agree that QNC Interior may contact me about this enquiry."
CONSENT_HELP = "We use your details only for this enquiry."
MESSAGE_MAX = 1000
PHONE_ERROR = "Enter a 10-digit mobile number, for example 98765 43210."


class MessageField(forms.CharField):
    """A line break counts as one character, as in the browser, which sends two."""

    def to_python(self, value):
        return super().to_python(value).replace("\r\n", "\n")


class EnquiryForm(forms.Form):
    """The error messages are also used by static/js/interiors.js, from the page."""

    # The four picture tiles. None chosen is fine.
    room = forms.ChoiceField(
        label="Which room?",
        required=False,
        choices=[(room["key"], room["name"]) for room in ROOMS],
        error_messages={"invalid_choice": "Choose one of the rooms, or none."},
    )
    name = forms.CharField(
        label="Full name",
        max_length=150,
        widget=forms.TextInput(attrs={"autocomplete": "name"}),
        error_messages={"required": "Enter your name."},
    )
    phone = forms.CharField(
        label="Mobile number",
        max_length=20,
        widget=forms.TextInput(
            attrs={"type": "tel", "autocomplete": "tel-national", "inputmode": "numeric"}
        ),
        error_messages={"required": PHONE_ERROR, "invalid": PHONE_ERROR},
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
        error_messages={"invalid": "Check the email address, or leave it empty."},
    )
    message = MessageField(
        label="Room size, what you need, or a question",
        max_length=MESSAGE_MAX,
        required=False,
        widget=forms.Textarea(attrs={"rows": 4}),
    )
    consent = forms.BooleanField(
        label=CONSENT,
        help_text=CONSENT_HELP,
        error_messages={"required": "Tick the box so we can contact you about this enquiry."},
    )
    # The honeypot: hidden from people by .in-trap, so only a bot fills it in.
    website = forms.CharField(
        label="Leave this empty",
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
