"""What the Contact page shows (PRD page 25, docs/DESIGN.md section 8.13). The address, phone,
opening hours, WhatsApp, email and directions come only from SiteSettings, and each is hidden
while blank.

SAMPLE PICTURES until the client sends photos, only while SHOW_SAMPLE_CONTENT is True."""

import re

from django.conf import settings

from content.interiors import tiles
from core.home_sample import picture, showroom_image
from core.states import STATES

PICTURE = "slide-1.jpg"
PHONE_PICTURE = "slide-1-phone.jpg"
INTRO = "Questions about furniture, interiors or an order? Get in touch with us here."

# An order number as customers see it (core.numbering): ORD/26-27/00001, or SAMPLE-ORD/...
# for the sample orders.
ORDER_NUMBER = re.compile(r"(?:SAMPLE-)?ORD/([0-9]{2})-([0-9]{2})/[0-9]{5,8}")


def order_number(value) -> str:
    """The order number in ?order=, or "" if it doesn't look like one. Only its format is
    checked, never whether the order exists, so the page tells nobody anything about it."""
    number = re.sub(r"\s+", "", str(value or "")[:60]).upper()
    found = ORDER_NUMBER.fullmatch(number)
    if not found or (int(found[1]) + 1) % 100 != int(found[2]):
        return ""
    return number


def page(order: str = "") -> dict:
    samples = settings.SHOW_SAMPLE_CONTENT
    return {
        "title": "Contact us",
        "intro": INTRO,
        "image": picture(PICTURE) | {"phone": picture(PHONE_PICTURE)} if samples else None,
        "showroom_image": showroom_image() if samples else None,
        # Without sample content there is no form until S2.
        "enquiry_title": "Send us an enquiry" if samples else "Enquiries",
        # A question about an order is not about a room.
        "tiles": [] if order else tiles(),
    }


def business_data(site, url: str) -> dict | None:
    """The shop for search engines, or None: never with sample content on, and only with the
    whole address and the phone filled in. Opening hours are free text, so they stay out until
    S2 adds proper hours."""
    details = (site.business_name, site.address_line1, site.city, site.pincode, site.phone_url)
    if settings.SHOW_SAMPLE_CONTENT or not all(details):
        return None
    street = ", ".join(part for part in (site.address_line1, site.address_line2) if part)
    return {
        "@context": "https://schema.org",
        "@type": "FurnitureStore",
        "name": site.business_name,
        "url": url,
        "telephone": site.phone_url.removeprefix("tel:"),
        "address": {
            "@type": "PostalAddress",
            "streetAddress": street,
            "addressLocality": site.city,
            "addressRegion": STATES[settings.SELLER_STATE_CODE],
            "postalCode": site.pincode,
            "addressCountry": "IN",
        },
    }
