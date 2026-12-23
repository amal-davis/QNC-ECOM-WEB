"""Log in, register and password reset forms (PRD ACC-01 to ACC-03, ACC-06), on Django's own
auth forms and our User model (email login)."""

import re

from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm, PasswordResetForm, SetPasswordForm
from django.core.exceptions import ValidationError

from . import ratelimit
from .managers import UserManager
from .models import User

TOO_MANY = "Too many tries. Please wait 15 minutes and try again."
WRONG = "The email or password is not right. Please check them and try again."
PASSWORD_RULES = (
    "At least 8 characters. Not only numbers, not a common password, and not too like your "
    "name or email."
)
PHONE_HELP = "A 10-digit mobile number, such as 98765 43210. We add +91 for you."
PHONE_ERROR = "Enter a 10-digit Indian mobile number, such as 98765 43210."


def normalise_phone(value: str) -> str | None:
    """A mobile number written as 98765 43210, 098765-43210 or +91 98765 43210, as
    +919876543210 (DATA_MODEL section 1). None when it is not a 10-digit Indian mobile."""
    digits = re.sub(r"[\s\-().]", "", value or "")
    if digits.startswith("+91"):
        digits = digits[3:]
    elif len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return f"+91{digits}" if re.fullmatch(r"[6-9]\d{9}", digits) else None


def _password_input(autocomplete):
    return forms.PasswordInput(attrs={"autocomplete": autocomplete})


class LoginForm(AuthenticationForm):
    """Email and password. A wrong email and a wrong password get the same message. Failed
    tries are limited per email and per IP address (ratelimit.LOGIN_EMAIL, LOGIN_IP)."""

    error_messages = {
        "invalid_login": WRONG,
        "inactive": "This account is not active. Please contact us.",
        "rate_limited": TOO_MANY,
    }

    def __init__(self, request=None, *args, **kwargs):
        super().__init__(request, *args, **kwargs)
        username = self.fields["username"]
        username.label = "Email"
        username.max_length = 254
        username.widget = forms.EmailInput(
            attrs={"autocomplete": "email", "autofocus": True, "maxlength": 254}
        )
        username.error_messages["required"] = "Enter your email."
        self.fields["password"].widget = _password_input("current-password")
        self.fields["password"].error_messages["required"] = "Enter your password."

    def clean(self):
        email = UserManager.normalize_email(self.cleaned_data.get("username"))
        ip = ratelimit.client_ip(self.request)
        if email and self.cleaned_data.get("password"):
            if ratelimit.blocked(ratelimit.LOGIN_EMAIL, email) or ratelimit.blocked(
                ratelimit.LOGIN_IP, ip
            ):
                raise ValidationError(self.error_messages["rate_limited"], code="rate_limited")
        try:
            cleaned = super().clean()
        except ValidationError:
            if email:
                ratelimit.hit(ratelimit.LOGIN_EMAIL, email)
            ratelimit.hit(ratelimit.LOGIN_IP, ip)
            raise
        ratelimit.clear(ratelimit.LOGIN_EMAIL, email)
        return cleaned


class RegisterForm(forms.Form):
    """Full name (stored in first_name; last_name stays blank), email, phone and password
    (ACC-01). Email is unique whatever its capitals; the phone is stored as +91XXXXXXXXXX."""

    full_name = forms.CharField(
        label="Full name",
        max_length=150,
        widget=forms.TextInput(attrs={"autocomplete": "name", "autofocus": True}),
        error_messages={"required": "Enter your full name."},
    )
    email = forms.EmailField(
        label="Email",
        max_length=254,
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
        error_messages={
            "required": "Enter your email.",
            "invalid": "Enter an email address like name@example.com.",
        },
    )
    phone = forms.CharField(
        label="Mobile number",
        max_length=20,
        help_text=PHONE_HELP,
        widget=forms.TextInput(attrs={"autocomplete": "tel-national", "inputmode": "tel"}),
        error_messages={"required": "Enter your mobile number."},
    )
    password = forms.CharField(
        label="Password",
        strip=False,
        help_text=PASSWORD_RULES,
        widget=_password_input("new-password"),
        error_messages={"required": "Choose a password."},
    )

    def __init__(self, *args, request=None, **kwargs):
        self.request = request
        super().__init__(*args, **kwargs)

    def clean_full_name(self):
        return " ".join(self.cleaned_data["full_name"].split())

    def clean_email(self):
        email = UserManager.normalize_email(self.cleaned_data["email"])
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError(
                "An account with this email already exists. Log in, or reset your password."
            )
        return email

    def clean_phone(self):
        phone = normalise_phone(self.cleaned_data["phone"])
        if phone is None:
            raise ValidationError(PHONE_ERROR)
        return phone

    def clean(self):
        cleaned = super().clean()
        if self.request is not None:
            ip = ratelimit.client_ip(self.request)
            if ratelimit.blocked(ratelimit.REGISTER_IP, ip):
                raise ValidationError(TOO_MANY.replace("15 minutes", "an hour"))
            ratelimit.hit(ratelimit.REGISTER_IP, ip)
        password = cleaned.get("password")
        if password:
            user = User(email=cleaned.get("email", ""), first_name=cleaned.get("full_name", ""))
            try:
                password_validation.validate_password(password, user)
            except ValidationError as error:
                self.add_error("password", error)
        return cleaned

    def save(self) -> User:
        data = self.cleaned_data
        return User.objects.create_user(
            data["email"], data["password"], first_name=data["full_name"], phone=data["phone"]
        )


class ResetForm(PasswordResetForm):
    email = forms.EmailField(
        label="Email",
        max_length=254,
        widget=forms.EmailInput(attrs={"autocomplete": "email", "autofocus": True}),
        error_messages={
            "required": "Enter your email.",
            "invalid": "Enter an email address like name@example.com.",
        },
    )


class NewPasswordForm(SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        first, second = self.fields["new_password1"], self.fields["new_password2"]
        first.label, first.help_text = "New password", PASSWORD_RULES
        second.label, second.help_text = "New password again", ""
        first.widget = _password_input("new-password")
        second.widget = _password_input("new-password")
        first.error_messages["required"] = "Choose a new password."
        second.error_messages["required"] = "Type the new password again."
        self.error_messages = {
            **self.error_messages,
            "password_mismatch": "The two passwords are not the same.",
        }
