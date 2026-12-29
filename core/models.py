import logging
import re
from urllib.parse import unquote, urlencode, urlsplit

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import EmailValidator, RegexValidator
from django.db import models, transaction

from core.states import STATES
from core.tax import CodeType, code_error, gst_rate_error

logger = logging.getLogger(__name__)


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


GSTIN_PATTERN = re.compile(r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]")
GSTIN_CHARACTERS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gstin_check_character(first_14: str) -> str:
    """The 15th character of a GSTIN, calculated from the first 14 (the GSTN checksum)."""
    total = 0
    for position, character in enumerate(first_14):
        product = GSTIN_CHARACTERS.index(character) * (2 if position % 2 else 1)
        total += product // 36 + product % 36
    return GSTIN_CHARACTERS[(36 - total % 36) % 36]


def gstin_error(gstin: str) -> str | None:
    """Return why a GSTIN is invalid, or None if it is valid."""
    if not GSTIN_PATTERN.fullmatch(gstin):
        return "Enter a 15-character GSTIN in capitals, such as 32ABCDE1234F1Z5."
    if gstin[14] != gstin_check_character(gstin[:14]):
        return "This GSTIN's last character doesn't match. Check it for a typing mistake."
    return None


def validate_email_list(value):
    if not isinstance(value, list):
        raise ValidationError("Enter a list of email addresses.")
    check = EmailValidator()
    for item in value:
        if not isinstance(item, str):
            raise ValidationError(f"{item!r} is not an email address.")
        check(item)


GOOGLE_MAPS_ERROR = (
    "Enter a Google Maps link that starts with https:// and is on google.com/maps, "
    "google.co.in/maps, maps.google.com, goo.gl/maps or maps.app.goo.gl."
)


def validate_google_maps_url(value):
    """Only https links on Google Maps, because "Get directions" sends visitors there."""
    try:
        parts = urlsplit(value)
        port = parts.port
    except ValueError:
        raise ValidationError(GOOGLE_MAPS_ERROR) from None
    host = (parts.hostname or "").removeprefix("www.")
    path = unquote(parts.path)
    on_maps = host in ("maps.google.com", "maps.app.goo.gl") or (
        host in ("google.com", "google.co.in", "goo.gl")
        and (path == "/maps" or path.startswith("/maps/"))
    )
    # "/maps/../url" is another Google page, which can send people on to any site.
    plain = parts.username is None and port is None and "\\" not in value and ".." not in path
    if parts.scheme != "https" or not on_maps or not plain:
        raise ValidationError(GOOGLE_MAPS_ERROR)


def tel_url(number: str) -> str:
    """A tel: link for a phone number (its digits and a leading +), or "" if there are none."""
    number = number.strip()
    digits = "".join(c for c in number if c.isdigit())
    if not digits:
        return ""
    return f"tel:{'+' if number.startswith('+') else ''}{digits}"


def text_lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


class SiteSettings(TimeStampedModel):
    """Business details used across the site. There is only one row, with pk 1.

    Read it with SiteSettings.load(), which caches it. Saving clears the cache.
    """

    CACHE_KEY = "core:site_settings:v1"
    # Saving clears the cache straight away. The timeout only limits how long a change made
    # outside Django, such as in the database shell, can go unseen.
    CACHE_TIMEOUT = 60 * 60

    business_name = models.CharField(max_length=150)
    legal_name = models.CharField(max_length=150, help_text="Printed on invoices.")
    gstin = models.CharField(
        "GSTIN",
        max_length=15,
        blank=True,
        help_text="May stay blank until the client supplies it. "
        "The first two digits must be the seller's state code.",
    )

    address_line1 = models.CharField(max_length=200)
    address_line2 = models.CharField(max_length=200, blank=True)
    city = models.CharField(max_length=80)
    district = models.CharField(max_length=80)
    pincode = models.CharField(
        max_length=6,
        validators=[RegexValidator(r"^[1-9][0-9]{5}$", "Enter six digits, not starting with 0.")],
    )

    phone = models.CharField(max_length=15)
    opening_hours = models.CharField(
        max_length=120,
        blank=True,
        help_text="Shown on the home page and Contact page, such as "
        '"Monday to Saturday, 9:30 am to 8 pm". Leave blank to hide it.',
    )
    whatsapp_number = models.CharField(max_length=15, blank=True)
    email = models.EmailField()
    google_maps_url = models.URLField(
        "Google Maps link",
        max_length=1000,
        blank=True,
        validators=[validate_google_maps_url],
        help_text='The showroom\'s own link from Google Maps ("Share", then "Copy link"). '
        '"Get directions" opens it. Leave blank to search Google Maps for the business name '
        "and address instead.",
    )
    map_embed_url = models.URLField(max_length=1000, blank=True)

    # Who to complain to, and the business behind the shop (docs/DESIGN.md sections 8.13 and
    # 8.15). The E-Commerce Rules ask for all of these; launch_check lists the blank ones.
    office_address = models.TextField(
        "head office address",
        max_length=500,
        blank=True,
        help_text="Only if it is not the showroom address above. One line of the address per line.",
    )
    branches = models.TextField(
        "other branches",
        max_length=2000,
        blank=True,
        help_text="The name and full address of each other branch, one branch per line.",
    )
    care_landline = models.CharField("customer care landline", max_length=20, blank=True)
    care_mobile = models.CharField("customer care mobile", max_length=20, blank=True)
    care_email = models.EmailField("customer care email", blank=True)
    grievance_name = models.CharField("grievance officer's name", max_length=100, blank=True)
    grievance_designation = models.CharField(
        "grievance officer's designation", max_length=100, blank=True
    )
    grievance_landline = models.CharField("grievance landline", max_length=20, blank=True)
    grievance_mobile = models.CharField("grievance mobile", max_length=20, blank=True)
    grievance_email = models.EmailField("grievance email", blank=True)

    # Shown on every product page and in the policy pages. Plain text; a blank line starts a
    # new paragraph.
    delivery_info = models.TextField(
        "delivery and installation",
        max_length=2000,
        blank=True,
        help_text="In general terms. Promise only what is always true.",
    )
    returns_info = models.TextField(
        "returns, refunds and exchange",
        max_length=2000,
        blank=True,
        help_text="A short version of the policy. The full text is on its own page.",
    )
    return_shipping = models.TextField(
        "cost of return shipping",
        max_length=500,
        blank=True,
        help_text="Who pays to send a product back, and how much.",
    )
    ways_to_pay = models.CharField(
        max_length=200, blank=True, help_text="Such as UPI, cards and netbanking."
    )

    audit_date = models.DateField(
        "dark patterns audit date", null=True, blank=True, help_text="Done again every year."
    )
    audit_signed_by = models.CharField(
        "audit signed by", max_length=150, blank=True, help_text="Name and designation."
    )

    facebook_url = models.URLField(blank=True)
    instagram_url = models.URLField(blank=True)
    youtube_url = models.URLField(blank=True)

    order_alert_emails = models.JSONField(
        default=list, blank=True, validators=[validate_email_list]
    )
    enquiry_alert_emails = models.JSONField(
        default=list, blank=True, validators=[validate_email_list]
    )
    careers_alert_emails = models.JSONField(
        default=list, blank=True, validators=[validate_email_list]
    )

    delivery_hsn_code = models.CharField(
        "delivery HSN or SAC code", max_length=8, blank=True, help_text="CA to confirm."
    )
    delivery_code_type = models.CharField(
        max_length=3, choices=CodeType.choices, blank=True, help_text="CA to confirm."
    )
    delivery_gst_rate = models.DecimalField(
        "delivery GST rate",
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="A percentage, so 18% is 18.00. CA to confirm.",
    )

    class Meta:
        verbose_name = "site settings"
        verbose_name_plural = "site settings"

    def __str__(self):
        return "Site settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        # Checked on every save, not only in forms (DATA_MODEL.md section 2). full_clean() is
        # not used here, so the empty row created by load() can still be saved.
        self.clean()
        if self.created_at is None:
            # A new instance saved over the existing row keeps the row's creation time.
            self.created_at = (
                SiteSettings.objects.filter(pk=1).values_list("created_at", flat=True).first()
            )
        super().save(*args, **kwargs)
        # After commit, so a reader can't put the old values back in the cache in between.
        # Outside a transaction this runs at once.
        transaction.on_commit(self.clear_cache)

    @property
    def whatsapp_url(self) -> str:
        """A wa.me chat link, or "" if no WhatsApp number is set."""
        digits = "".join(c for c in self.whatsapp_number if c.isdigit())
        return f"https://wa.me/{digits}" if digits else ""

    @property
    def social_links(self) -> list[tuple[str, str, str]]:
        """The footer's social icons, in order: (icon name, label, URL or "" if blank).

        All four are always listed: the footer shows a blank one as a plain icon, not a link.
        """
        return [
            ("facebook", "Facebook", self.facebook_url),
            ("instagram", "Instagram", self.instagram_url),
            ("youtube", "YouTube", self.youtube_url),
            ("whatsapp", "WhatsApp", self.whatsapp_url),
        ]

    @property
    def address_lines(self) -> list[str]:
        """The showroom address on one or two lines, with blank parts left out.

        Line 1 is the street address; line 2 is the town, district, state and PIN code. The
        state is the seller's state (SELLER_STATE_CODE). Returns [] if no address is filled in.
        """
        street = ", ".join(part for part in (self.address_line1, self.address_line2) if part)
        places = [self.city]
        if self.district and self.district.casefold() != self.city.casefold():
            places.append(self.district)
        places = [part for part in places if part]
        if not (street or places or self.pincode):
            return []
        places.append(STATES.get(settings.SELLER_STATE_CODE, ""))
        town = ", ".join(part for part in places if part)
        if self.pincode:
            town = f"{town} {self.pincode}" if town else self.pincode
        return [line for line in (street, town) if line]

    @property
    def phone_url(self) -> str:
        """A tel: link for the phone number, or "" if none is set."""
        return tel_url(self.phone)

    @property
    def office_lines(self) -> list[str]:
        """The head office address: its own if filled in, otherwise the showroom's."""
        return text_lines(self.office_address) or self.address_lines

    @property
    def branch_lines(self) -> list[str]:
        """The other branches, one each."""
        return text_lines(self.branches)

    @property
    def directions_url(self) -> str:
        """Where "Get directions" goes: the Google Maps link if one is set, otherwise a Google
        Maps search for the business name and full address, or "" with no address either.

        The search uses Google's documented URL (api=1), with the query URL-encoded.
        """
        if self.google_maps_url:
            return self.google_maps_url
        lines = self.address_lines
        if not lines:
            return ""
        query = ", ".join(part for part in (self.business_name, *lines) if part)
        return "https://www.google.com/maps/search/?" + urlencode({"api": "1", "query": query})

    @classmethod
    def load(cls) -> "SiteSettings":
        """Return the single row, from the cache if possible. Creates the row if missing.

        If Redis is down, the row is read from the database and the error is logged, so the
        site keeps working.
        """
        try:
            instance = cache.get(cls.CACHE_KEY)
        except Exception as error:
            logger.warning(
                "Cache unavailable, reading site settings from the database: %s", _describe(error)
            )
            return cls.objects.get_or_create(pk=1)[0]

        if instance is None:
            instance, _ = cls.objects.get_or_create(pk=1)
            try:
                cache.set(cls.CACHE_KEY, instance, cls.CACHE_TIMEOUT)
            except Exception as error:
                logger.warning("Cache unavailable, site settings not cached: %s", _describe(error))
        return instance

    @classmethod
    def clear_cache(cls):
        try:
            cache.delete(cls.CACHE_KEY)
        except Exception as error:
            # The saved row is not affected. The cached copy expires within CACHE_TIMEOUT.
            logger.error(
                "Cache unavailable, old site settings may show for up to an hour: %s",
                _describe(error),
            )

    def clean(self):
        super().clean()
        errors = {}

        if self.gstin:
            problem = gstin_error(self.gstin)
            if problem is None and self.gstin[:2] != settings.SELLER_STATE_CODE:
                problem = (
                    f"The first two digits must be {settings.SELLER_STATE_CODE}, "
                    "the seller's state code."
                )
            if problem:
                errors["gstin"] = problem

        delivery = {
            "delivery_hsn_code": self.delivery_hsn_code,
            "delivery_code_type": self.delivery_code_type,
            "delivery_gst_rate": self.delivery_gst_rate,
        }
        blank = [name for name, value in delivery.items() if value in ("", None)]
        if blank and len(blank) < len(delivery):
            for name in blank:
                errors[name] = "Fill in all three delivery fields, or leave all three blank."
        if not blank:
            problem = code_error(self.delivery_hsn_code, self.delivery_code_type)
            if problem:
                errors["delivery_hsn_code"] = _sentence(problem)
        if self.delivery_gst_rate is not None:
            problem = gst_rate_error(self.delivery_gst_rate)
            if problem:
                errors["delivery_gst_rate"] = _sentence(problem.replace("'gst_rate'", "the rate"))

        if errors:
            raise ValidationError(errors)


def _describe(error: Exception) -> str:
    """The error's type and message. Redis errors name the host and port, never a password."""
    return f"{type(error).__name__}: {error}"


def _sentence(text: str) -> str:
    return text[0].upper() + text[1:] + "."


class NumberSequence(TimeStampedModel):
    """The last number issued for one prefix and financial year. Use core.numbering."""

    key = models.CharField(max_length=40, unique=True, help_text="Such as INV:26-27.")
    last_value = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"{self.key} = {self.last_value}"
