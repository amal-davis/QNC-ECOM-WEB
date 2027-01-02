"""What still stops the shop from opening, for the launch_check command (PRD section 11).

Checked the way production works, whatever SHOW_SAMPLE_CONTENT is here. Two kinds of item:
found by looking (pages, policy text, site settings, products), and CONFIRM, which no code can
check: take an item out of that list only when a person has done it.
"""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import URLPattern, URLResolver, get_resolver

from content import about
from core import home_pictures, policies
from core.models import SiteSettings
from core.nav_sample import ROOMS, TOP_LINKS
from core.views import coming_soon

# Site settings that must be filled in: field, and what it is for.
SETTINGS = {
    "business_name": "the shop's name on every page",
    "legal_name": "footer, Contact page, Terms and invoices",
    "gstin": "footer, Terms and invoices",
    "address_line1": "the showroom address",
    "city": "the showroom address",
    "district": "the showroom address",
    "pincode": "the showroom address",
    "phone": "the footer and Contact page",
    "email": "the footer and Contact page",
    "opening_hours": "the Contact page",
    "google_maps_url": '"Get directions"',
    "care_landline": "customer care on the Contact page",
    "care_mobile": "customer care on the Contact page",
    "care_email": "customer care on the Contact page",
    "grievance_name": "the grievance officer on the Contact page",
    "grievance_designation": "the grievance officer on the Contact page",
    "grievance_landline": "the grievance officer on the Contact page",
    "grievance_mobile": "the grievance officer on the Contact page",
    "grievance_email": "the grievance officer on the Contact page",
    "delivery_info": "Delivery on product pages",
    "returns_info": "Returns and warranty on product pages",
    "return_shipping": "product pages and the refund policy",
    "ways_to_pay": "product pages and the Terms",
    "audit_date": "the dark patterns certificate",
    "audit_signed_by": "the dark patterns certificate",
    "order_alert_emails": "who gets order emails",
    "enquiry_alert_emails": "who gets enquiry emails",
    "delivery_hsn_code": "GST on delivery (CA to confirm)",
}

# Blank is allowed, but someone must say that blank is right.
BLANK_IS_ALLOWED = {
    "office_address": "blank says the head office is the showroom",
    "branches": "blank says there is no other branch",
    "whatsapp_number": "blank hides every WhatsApp button",
    "facebook_url": "blank shows an icon that is not a link",
    "instagram_url": "blank shows an icon that is not a link",
    "youtube_url": "blank shows an icon that is not a link",
}

CONFIRM = [
    "Lawyer: the prior-price rule. Until then no struck price, % off or Discount filter shows on "
    "production (core.templatetags.money.prior_price_shown).",
    "Lawyer: the complaint steps and every policy page.",
    "Lawyer: whether checkout may need an account (PRD D4, docs/GUEST_CHECKOUT_PLAN.md).",
    "CA: HSN codes, GST rates and how delivery is taxed.",
    "QNC: country of origin for every product, and the importer of imported ones.",
    "QNC: a warranty for each product, or none.",
    "QNC: join the National Consumer Helpline's process.",
    "QNC: do the dark patterns self-audit, with the 3D planner's pages, and repeat it every year.",
    "QNC: the wording of the home, interior, Contact and About pages.",
]


def _patterns(resolver, prefix="/"):
    for item in resolver.url_patterns:
        path = prefix + str(item.pattern)
        if isinstance(item, URLResolver):
            yield from _patterns(item, path)
        elif isinstance(item, URLPattern):
            yield path, item


def unfinished_pages() -> list[str]:
    """Pages that still say "This page is being prepared"."""
    return [
        f"{path}: still says it is being prepared"
        for path, item in _patterns(get_resolver())
        if item.callback is coming_soon
    ]


def policy_problems(site) -> list[str]:
    found = []
    for policy in policies.POLICIES:
        needs = policies.missing(policy, site)
        found += [f"{policy.url} {need}" for need in needs]
    steps = policies.section_view(policies.COMPLAINT_STEPS, site)
    found += [f"/contact/#grievance {steps['title']}: {need}" for need in steps["missing"]]
    return found


def _label(name) -> str:
    label = SiteSettings._meta.get_field(name).verbose_name
    return label[:1].upper() + label[1:]


def setting_problems(site) -> list[str]:
    return [f"{_label(name)}: {use}" for name, use in SETTINGS.items() if not getattr(site, name)]


def sample_problems() -> list[str]:
    """What is still a sample or a placeholder in the code itself. S2 and S3 remove these lines
    with the code they name."""
    found = [
        "Products: the catalogue holds samples only, so the production shop is empty (S2)",
        "Enquiries: the form is a sample, so production has contact buttons instead (S2)",
        "Cart, coupons, orders and payment: samples only, so nobody can order (S3)",
        "Delivery charges: not set up (PRD D3, S3)",
    ]
    if settings.SHOW_SAMPLE_CONTENT:
        found.append("SHOW_SAMPLE_CONTENT is True on this site. Production must have False")
    return found


def sample_accounts() -> list[str]:
    """Users with an @example.com email: test log ins (create_sample_login), never customers."""
    users = get_user_model().objects.filter(email__iendswith="@example.com").order_by("email")
    return [f"{email}: delete this test account" for email in users.values_list("email", flat=True)]


def picture_slots() -> list[tuple[str, str]]:
    """(page, picture) for every place that needs a real photo from QNC (the 3D scene's come from
    the planner team and are warnings: scene_pictures). The home page's slots
    leave the list once they hold QNC's own photo (core.home_pictures). The rest are all empty:
    until S2 those pages can hold only samples, which never show on production
    (core.home_sample.picture). S2 reads the Category, RoomPage, RoomPhoto and
    ProductImage rows here instead, and lists only the ones without a photo."""
    menu = [top["label"] for top in TOP_LINKS if top["image"]]
    rooms = [name for name, _slug in ROOMS]
    home, hub = "Home page", "Home interior"
    slots = [
        (home, f"{slot.what} ({name})")
        for name, slot in home_pictures.SLOTS.items()
        if slot.needed and not home_pictures.is_real(name)
    ]
    slots += [("Menu", name) for name in menu]
    slots += [(hub, "banner, a wide and a phone photo")]
    slots += [(hub, name) for name in rooms]
    slots += [(hub, "the showroom")]
    for name, slug in ROOMS:
        page = f"/home-interior/{slug}/"
        slots += [(page, "main photo"), (page, f"photos of finished work ({name.lower()})")]
    slots += [("Contact", "banner, a wide and a phone photo"), ("Contact", "the showroom")]
    slots += [("Policy pages", "banner (the Contact page's)")]
    slots += [("About us", "banner, a wide and a tall photo"), ("About us", "who we are")]
    slots += [("About us", "the showroom")]
    slots += [("Product pages", "photos of every product, at least 2000 pixels square")]
    return slots


# Decorative only: these pages are finished in plain navy, so a missing photo is a warning and
# never holds up the launch.
DECORATIVE_SLOTS = [
    ("Track your order", "banner"),
    ("Order confirmation", "one photo beside the thank-you"),
    ("Order history and order page", "banner"),
]


def scene_pictures() -> list[str]:
    """The general 3D scene's pictures still to come from the planner team
    (docs/INTERNAL_TODO.md). Warnings: production has the plain band until all four are real."""
    return [
        f"{slot.what} ({name})"
        for name, slot in home_pictures.SLOTS.items()
        if not slot.needed and not slot.room and not home_pictures.is_real(name)
    ]


def room_scene_pictures() -> list[str]:
    """One line for each room page whose own 3D scene is not complete, also for the planner
    team. The page has the general scene until then. The living room's own is the general one,
    which scene_pictures() lists."""
    found = []
    for room, name in home_pictures.SCENE_ROOMS.items():
        if room == home_pictures.GENERAL_ROOM:
            continue
        slots = home_pictures.scene_slots(room)
        ready = sum(map(home_pictures.is_real, slots))
        if ready < len(slots):
            found.append(f"{name}: {ready} of 4 ({slots[0]} to {slots[-1]})")
    return found


def samples_in_use() -> list[str]:
    """Every needed sample picture in the home page's slots, with where it came from. Each must be
    replaced by QNC's own photo; until then its credit must be known (CREDITS.md)."""
    found = []
    for name, slot in home_pictures.SLOTS.items():
        source = home_pictures.sample_source(name)
        if source and slot.needed:
            found.append(f"{slot.what} ({name}): {source}")
    return found


def _slot_lines(slots) -> list[str]:
    return [f"{page}: {what}" for page, what in slots]


def warnings() -> list[tuple[str, list[str]]]:
    """(heading, items), like report(), for what can come after the launch."""
    groups = [
        ("Decorative photos (plain navy until then)", _slot_lines(DECORATIVE_SLOTS)),
        ("3D pictures from the planner team (a plain band until then)", scene_pictures()),
        ("3D pictures of each room (the general ones until then)", room_scene_pictures()),
    ]
    return [(title, items) for title, items in groups if items]


def report() -> list[tuple[str, list[str]]]:
    """(heading, items) for each group with something in it. Every item stops the launch."""
    site = SiteSettings.load()
    blank = [
        f"{_label(name)}: {what}"
        for name, what in BLANK_IS_ALLOWED.items()
        if not getattr(site, name)
    ]
    groups = [
        ("Pages not built", unfinished_pages()),
        ("Policy text missing (the page is a 404 on production)", policy_problems(site)),
        ("About page text missing (the page is a 404 on production)", about.missing()),
        ("About page sections left blank: is that right?", about.missing(about.OPTIONAL)),
        ("Site settings missing", setting_problems(site)),
        ("Site settings left blank: is that right?", blank),
        (
            "Real photos missing (the place is plain or hidden on production)",
            _slot_lines(picture_slots()),
        ),
        ("Sample pictures still in use on the home page, and their source", samples_in_use()),
        ("Samples and placeholders", sample_problems()),
        ("Test accounts (@example.com)", sample_accounts()),
        ("To confirm by a person", CONFIRM),
    ]
    return [(title, items) for title, items in groups if items]
