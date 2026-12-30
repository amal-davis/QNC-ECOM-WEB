"""What the Contact page shows (PRD page 25, docs/DESIGN.md section 8.13). The address, phone,
opening hours, WhatsApp, email and directions come only from SiteSettings, and each is hidden
while blank.

SAMPLE PICTURES until the client sends photos, only while SHOW_SAMPLE_CONTENT is True."""

import re

from django.conf import settings

from content.interiors import tiles
from core import policies
from core.home_sample import picture, showroom_image
from core.models import tel_url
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


def grievance(site, host: str) -> dict | None:
    """The section /contact/#grievance: customer care, the grievance officer, how to complain
    and the business itself, all from site settings. Blank details are hidden, and with sample
    content a marked box lists them. None: nothing to show."""
    samples = settings.SHOW_SAMPLE_CONTENT
    groups = []

    def group(title, rows):
        found = [
            {"label": label, "lines": value if isinstance(value, list) else [value], "url": url}
            for label, value, url in rows
            if value
        ]
        blank = [label for label, value, _ in rows if not value] if samples else []
        if found or blank:
            groups.append({"title": title, "rows": found, "blank": blank})

    def mail(address):
        return f"mailto:{address}" if address else ""

    group(
        "Customer care",
        [
            ("Landline", site.care_landline, tel_url(site.care_landline)),
            ("Mobile", site.care_mobile, tel_url(site.care_mobile)),
            ("Email", site.care_email, mail(site.care_email)),
        ],
    )
    if policies.grievance_shown(site):
        group(
            "Grievance officer",
            [
                ("Name", site.grievance_name, ""),
                ("Designation", site.grievance_designation, ""),
                ("Landline", site.grievance_landline, tel_url(site.grievance_landline)),
                ("Mobile", site.grievance_mobile, tel_url(site.grievance_mobile)),
                ("Email", site.grievance_email, mail(site.grievance_email)),
            ],
        )
    # Not a blank to fill in: many shops have no other branch.
    branches = [("Branches", site.branch_lines, "")] if site.branch_lines else []
    group(
        "About the business",
        [
            ("Legal name", site.legal_name, ""),
            ("Head office", site.office_lines, ""),
            *branches,
            ("Website", host, ""),
        ]
        if site.legal_name or site.office_lines or samples
        else [],
    )
    steps = policies.section_view(policies.COMPLAINT_STEPS, site)
    if not samples and not steps["blocks"]:
        steps = None
    return {"groups": groups, "steps": steps} if groups or steps else None


def business_data(site, url: str) -> dict | None:
    """The shop for search engines, or None: never with sample content on, and only with the
    whole address and the phone filled in. Opening hours are free text, so they stay out until
    S2 adds proper hours."""
    details = (site.business_name, site.address_line1, site.city, site.pincode, site.phone_url)
    if settings.SHOW_SAMPLE_CONTENT or not all(details):
        return None
    return {
        "@context": "https://schema.org",
        "@type": "FurnitureStore",
        "name": site.business_name,
        "url": url,
        "telephone": site.phone_url.removeprefix("tel:"),
        "address": postal_address(site),
    }


def postal_address(site) -> dict | None:
    """The showroom's address for search engines, or None until it is whole."""
    if not (site.address_line1 and site.city and site.pincode):
        return None
    return {
        "@type": "PostalAddress",
        "streetAddress": ", ".join(p for p in (site.address_line1, site.address_line2) if p),
        "addressLocality": site.city,
        "addressRegion": STATES[settings.SELLER_STATE_CODE],
        "postalCode": site.pincode,
        "addressCountry": "IN",
    }
