"""The About page, /about/ (PRD page 2, docs/DESIGN.md section 8.16).

NO TEXT HERE IS INVENTED. Each section says what QNC must send ("needed"), and "text" stays blank
until QNC approves its own wording. "needed" may not suggest a year, a number, an award or a
promise.

- SHOW_SAMPLE_CONTENT True (dev and staging): the page opens, with SAMPLE_TEXT and a "Sample text"
  tag in place of each missing text (a marked "[Text from QNC]" box if there is no sample).
- False (production): the page is a 404, and the footer's About link is hidden, until every text in
  REQUIRED is filled in. A blank text in OPTIONAL only hides its section. Photos never close the
  page: without them it has a plain layout. SAMPLE_TEXT never shows and never counts.

To publish the page: fill in the text (plain text; an empty line starts a paragraph and lines that
start with "- " make a list). The business details come only from site settings.

S2 moves the text to the Page model (docs/DATA_MODEL.md section 9), keeping this shape."""

from dataclasses import replace

from django.conf import settings
from django.urls import reverse

from content.contact import postal_address
from content.interiors import hub_plan
from core.home_sample import picture, ranges, showroom_image
from core.models import SiteSettings
from core.policies import Section, section_view

TITLE = "About us"

SECTIONS = {
    "banner": Section(
        "banner",
        "Banner line",
        needed="One line that says what QNC does.",
    ),
    "story": Section(
        "who-we-are",
        "Who we are",
        needed="QNC's story, in two to four short paragraphs.",
    ),
    "range": Section(
        "what-we-make",
        "What we make and sell",
        needed="What QNC makes itself, and what it buys in and sells.",
    ),
    "work": Section(
        "how-we-work",
        "How we work",
        needed="How QNC works with a customer, for furniture and for interiors.",
    ),
    # Shorten the title if QNC sends only one of the two.
    "team": Section(
        "team",
        "Our team and values",
        needed="About the team or QNC's values. Names and photos only with each person's "
        "permission.",
    ),
}

# SAMPLE TEXT, not QNC's: only to show the layout while SHOW_SAMPLE_CONTENT is True. It is never
# read by missing() or is_open(), so it can't open the page on production. Never copy it into
# SECTIONS: that text comes from QNC.
SAMPLE_TEXT = {
    "banner": "Furniture and home interiors for Kerala homes.",
    "story": "QNC Interior is a furniture and home interiors business in Kerala. Our name stands "
    "for Quality Never Compromise, and that is how we choose every piece we sell.\n\n"
    "We help families furnish their homes, from a single almirah to a full kitchen, bedroom or "
    "living room. You can shop online, visit our showroom, or plan your room in 3D and talk it "
    "through with us.",
    "range": "Steel and wooden furniture, sofas, furniture for children and home accessories, "
    "along with kitchens, wardrobes and full room interiors. Some pieces are made to order in the "
    "size and finish you choose.",
    "work": "Tell us about your room through the enquiry form, on WhatsApp or at the showroom. We "
    "help you choose pieces and finishes that fit your space and budget, and give you a clear "
    "quote with GST included. Once you confirm, we arrange production where needed and delivery "
    "to your home.",
    "team": "- Clear prices: the price you see includes GST.\n"
    "- Made to fit: we plan around your room and how you use it.\n"
    "- Easy to reach: by phone, WhatsApp or at our showroom.",
}
SAMPLE_TITLES = {"team": "Our values"}

REQUIRED = ("banner", "story", "range")
OPTIONAL = ("work", "team")
BUSINESS = Section(
    "business",
    "Business details",
    facts=(
        ("Legal name", "legal_name"),
        ("GSTIN", "gstin"),
        ("Head office address", "office_lines"),
    ),
)


def missing(keys=REQUIRED) -> list[str]:
    """What QNC still has to send, for launch_check. None of REQUIRED missing: the page opens."""
    found = [SECTIONS[key] for key in keys]
    return [f"{s.title}: {s.needed}" for s in found if not s.text.strip()]


def is_open() -> bool:
    return settings.SHOW_SAMPLE_CONTENT or not missing()


def url() -> str:
    """For the footer: blank while the page is closed, so nothing links to a 404."""
    return reverse("content:about") if is_open() else ""


def page(site) -> dict:
    samples = settings.SHOW_SAMPLE_CONTENT
    view = {key: _view(section, site, key) for key, section in SECTIONS.items()}
    story = view["story"]
    shop = ranges()
    interior = {
        "name": "Home interior",
        "url": reverse("content:home_interior"),
        "image": picture("kitchen.jpg"),
    }
    return {
        "title": TITLE,
        # The description for search engines: only QNC's own line.
        "intro": " ".join(SECTIONS["banner"].text.split()) or TITLE,
        "banner": view["banner"],
        "image": picture("living.jpg"),
        # The first paragraph goes in the panel over the picture, the rest under it.
        "story": story | {"lead": story["blocks"][:1], "rest": story["blocks"][1:]},
        "story_image": picture("dining.jpg"),
        "range": view["range"],
        "ranges": shop,
        "interior": interior,
        "links": [*shop, interior],
        "more": [view[key] for key in OPTIONAL if view[key]["blocks"] or view[key]["missing"]],
        "plan": hub_plan(reverse("content:home_interior") + "#enquiry"),
        "showroom_image": showroom_image(),
        "business": _view(BUSINESS, site),
        "sample": samples,
    }


def _view(section, site, key="") -> dict:
    """A section for the template. "sample" is True when its text is SAMPLE_TEXT."""
    samples = settings.SHOW_SAMPLE_CONTENT
    sample = samples and key in SAMPLE_TEXT and not section.text.strip()
    if sample:
        title = SAMPLE_TITLES.get(key, section.title)
        section = replace(section, title=title, text=SAMPLE_TEXT[key])
    view = section_view(section, site) | {"sample": sample}
    if not samples:
        view["missing"] = []
    return view


def organization(site: SiteSettings, home: str, logo: str) -> dict | None:
    """The business for search engines, or None: never with sample content on, and only with both
    names filled in. Blank details are left out. No GSTIN: people can read it on the page."""
    if settings.SHOW_SAMPLE_CONTENT or not (site.business_name and site.legal_name):
        return None
    # A head office of its own is free text, so it can't be split into parts.
    office = ", ".join(site.office_lines) if site.office_address.strip() else ""
    social = [link for name, _label, link in site.social_links if link and name != "whatsapp"]
    details = {
        "telephone": site.phone_url.removeprefix("tel:"),
        "email": site.email,
        "address": office or postal_address(site),
        "sameAs": social,
    }
    return {
        "@context": "https://schema.org",
        "@type": "Organization",
        "name": site.business_name,
        "legalName": site.legal_name,
        "url": home,
        "logo": logo,
        **{key: value for key, value in details.items() if value},
    }
