"""The policy pages: their sections, their text and whether each is ready to show (PRD page 26,
docs/DESIGN.md section 8.15). In core, because the footer, cart, product page, register form and
checkout all link to them.

NO TEXT HERE IS INVENTED. Each section says what QNC must send ("needed"), and "text" stays blank
until QNC and its lawyer approve the wording. Nothing in "needed" may state a rule, a number of
days or a fee.

- SHOW_SAMPLE_CONTENT True (dev and staging): every page opens, with a marked "[Text from QNC]"
  box in place of each missing part.
- False (production): a page with anything missing is a 404, and every link to it disappears.
  Checkout stays closed until the Terms, Refund and Shipping policies are all published.

To publish a page: fill in each section's text (plain text; an empty line starts a paragraph and
lines that start with "- " make a list), and set the page's "updated" date. Values from site
settings (setting= and facts=) are filled in there, never here.

S2 moves the text to the Page model (docs/DATA_MODEL.md section 9), keeping this shape.
"""

from dataclasses import dataclass
from datetime import date

from django.conf import settings
from django.urls import reverse

from core.models import SiteSettings

CONTENTS_FROM = 4  # A page with this many sections has a contents list.


@dataclass(frozen=True)
class Section:
    key: str  # its id on the page: /terms/#payment
    title: str
    needed: str = ""  # what QNC must send. Blank: the section is only its facts.
    text: str = ""
    setting: str = ""  # the text comes from this SiteSettings field instead
    facts: tuple = ()  # (label, SiteSettings attribute), each one needed


@dataclass(frozen=True)
class Policy:
    key: str
    url_name: str
    title: str
    label: str  # in the footer
    intro: str
    sections: tuple
    updated: date | None = None

    @property
    def url(self) -> str:
        return reverse(f"content:{self.url_name}")


POLICIES = [
    Policy(
        "privacy",
        "privacy_policy",
        "Privacy policy",
        "Privacy",
        "What we do with your personal details.",
        (
            Section(
                "collect",
                "What we collect",
                "Which details the shop, the enquiry form and the 3D planner collect.",
            ),
            Section("why", "Why we use it", "What each detail is used for."),
            Section(
                "share",
                "Who we share it with",
                "Each company that gets customer details, such as the payment company and the "
                "courier.",
            ),
            Section("keep", "How long we keep it", "How long each kind of detail is kept."),
            Section(
                "rights",
                "Your rights",
                "How a customer sees, corrects or deletes their details, and takes back consent.",
            ),
            Section("contact", "Contact", "Who answers questions about personal details."),
        ),
    ),
    Policy(
        "terms",
        "terms",
        "Terms and conditions",
        "Terms",
        "The terms that apply when you use this website and order from us.",
        (
            Section(
                "who",
                "Who we are",
                facts=(
                    ("Legal name", "legal_name"),
                    ("Head office", "office_lines"),
                    ("GSTIN", "gstin"),
                ),
            ),
            Section("orders", "Orders", "When an order is accepted, and when it can be refused."),
            Section(
                "prices", "Prices and GST", "What prices include, and how a wrong price is handled."
            ),
            Section(
                "payment",
                "Ways to pay",
                "The ways to pay (site settings, Ways to pay).",
                setting="ways_to_pay",
            ),
            Section(
                "cancellation",
                "Cancellation",
                "When the customer or QNC can cancel, and what follows.",
            ),
            Section(
                "liability", "Liability", "What QNC is responsible for. The lawyer writes this."
            ),
            Section(
                "disputes", "Disputes", "The law and the courts that apply. The lawyer writes this."
            ),
        ),
    ),
    Policy(
        "refund",
        "refund_policy",
        "Returns, refunds and exchange",
        "Refunds",
        "How returns, refunds, exchanges and cancellations work.",
        (
            Section(
                "returns",
                "What can be returned",
                "Which products can be returned, in what condition, and by when.",
            ),
            Section(
                "ask", "How to ask for a return", "What the customer does, and what QNC does next."
            ),
            Section(
                "return-shipping",
                "Cost of return shipping",
                "Who pays to send a product back, and how much (site settings, Cost of return "
                "shipping).",
                setting="return_shipping",
            ),
            Section("refunds", "Refunds", "How and when the money is paid back."),
            Section("exchange", "Exchange", "Whether products can be exchanged, and how."),
            Section(
                "cancellation",
                "Cancelling an order",
                "Until when an order can be cancelled, and how.",
            ),
            Section(
                "made-to-order",
                "Made-to-order furniture",
                "Whether returns and cancellation differ for furniture made to order.",
            ),
        ),
    ),
    Policy(
        "shipping",
        "shipping_policy",
        "Shipping and delivery",
        "Shipping",
        "How your order reaches you.",
        (
            Section("where", "Where we deliver", "The states and places QNC delivers to."),
            Section(
                "charges",
                "Delivery charges",
                "What delivery costs, or how the charge is worked out.",
            ),
            Section("timing", "Delivery time", "How long delivery takes, if QNC wants to say."),
            Section(
                "made-to-order",
                "Made-to-order furniture",
                "How the customer learns when it is ready.",
            ),
            Section(
                "installation", "Installation", "What is assembled or installed, and what it costs."
            ),
            Section(
                "damage", "Damage on arrival", "What to do if something arrives damaged or wrong."
            ),
        ),
    ),
    Policy(
        "warranty",
        "warranty",
        "Warranty",
        "Warranty",
        "What our warranty covers and how to claim.",
        (
            Section(
                "covered",
                "What is covered",
                "Which products have a warranty, for what, and how long.",
            ),
            Section("not-covered", "What is not covered", "What the warranty leaves out."),
            Section("claim", "How to claim", "What the customer sends, and what QNC does next."),
        ),
    ),
    Policy(
        "dark_patterns",
        "dark_patterns",
        "Dark patterns certificate",
        "Dark patterns certificate",
        "Our yearly check that this website does not mislead or pressure customers.",
        (
            Section(
                "statement",
                "Our statement",
                "The certificate's wording, after the check is done. The lawyer confirms it.",
            ),
            Section(
                "audit",
                "The self-audit",
                facts=(("Date of the audit", "audit_date"), ("Signed by", "audit_signed_by")),
            ),
        ),
    ),
]
BY_KEY = {policy.key: policy for policy in POLICIES}

# On /contact/#grievance (docs/DESIGN.md section 8.13), written like a policy section.
COMPLAINT_STEPS = Section(
    "complaint",
    "How to make a complaint",
    "How to send a complaint, and what happens next. The lawyer confirms the times the rules set "
    "for the first answer and for solving it.",
)

# The customer agrees to these at checkout.
CHECKOUT_NEEDS = ("terms", "refund", "shipping")


def blocks(text: str) -> list[dict]:
    """Plain text as paragraphs and lists: [{"items_list": [...]} or {"text": ...}]."""
    result, lines = [], []

    def close():
        if lines:
            result.append({"text": " ".join(lines)})
            lines.clear()

    for line in [part.strip() for part in text.splitlines()]:
        if line.startswith("- "):
            close()
            if not result or "items_list" not in result[-1]:
                result.append({"items_list": []})
            result[-1]["items_list"].append(line[2:].strip())
        elif line:
            lines.append(line)
        else:
            close()
            # Two lists with an empty line between them stay apart.
            result.append({"gap": True})
    close()
    return [block for block in result if "gap" not in block]


def section_view(section: Section, site) -> dict:
    """A section for the template. "missing" lists what QNC still has to give; the template
    shows it only with sample content."""
    text = getattr(site, section.setting) if section.setting else section.text
    facts, missing = [], []
    if section.needed and not text.strip():
        missing.append(section.needed)
    for label, name in section.facts:
        value = getattr(site, name)
        if value:
            lines = value if isinstance(value, list) else [value]
            facts.append({"label": label, "lines": lines, "is_date": isinstance(value, date)})
        else:
            missing.append(f"{label} (site settings).")
    return {
        "key": section.key,
        "title": section.title,
        "blocks": blocks(text),
        "facts": facts,
        "missing": missing,
    }


def policy_view(policy: Policy, site) -> dict:
    sections = [section_view(section, site) for section in policy.sections]
    return {
        "key": policy.key,
        "title": policy.title,
        "intro": policy.intro,
        "updated": policy.updated,
        "sections": sections,
        "contents": len(sections) >= CONTENTS_FROM,
        "complete": bool(policy.updated) and not any(s["missing"] for s in sections),
    }


def missing(policy: Policy, site) -> list[str]:
    """What the page still needs, for launch_check. Empty: production shows the page."""
    view = policy_view(policy, site)
    found = [f"{s['title']}: {need}" for s in view["sections"] for need in s["missing"]]
    if not policy.updated:
        found.append('The "last updated" date.')
    return found


def is_open(policy: Policy, site=None) -> bool:
    """Whether the page opens on this site."""
    if settings.SHOW_SAMPLE_CONTENT:
        return True
    return policy_view(policy, site or SiteSettings.load())["complete"]


def checkout_open(site=None) -> bool:
    """Customers must be able to read what they agree to at checkout."""
    return all(is_open(BY_KEY[key], site) for key in CHECKOUT_NEEDS)


def links() -> dict:
    """For every template, as "policies": each page's URL, or "" while the page is closed, so a
    template can never link to a 404. {% if policies.terms %}<a href="{{ policies.terms }}">"""
    site = SiteSettings.load()
    found = {policy.key: policy.url if is_open(policy, site) else "" for policy in POLICIES}
    found["footer"] = [
        {"label": policy.label, "url": found[policy.key]}
        for policy in POLICIES
        if found[policy.key]
    ]
    if grievance_shown(site):
        link = {"label": "Grievance officer", "url": reverse("content:contact") + "#grievance"}
        at = next((n for n, p in enumerate(found["footer"]) if p["label"] == "Warranty"), -1)
        found["footer"].insert(at + 1 if at >= 0 else len(found["footer"]), link)
    found["checkout_open"] = checkout_open(site)
    return found


def grievance_shown(site) -> bool:
    """The officer's name and at least one way to reach them (or the marked boxes)."""
    reach = site.grievance_landline or site.grievance_mobile or site.grievance_email
    return settings.SHOW_SAMPLE_CONTENT or bool(site.grievance_name and reach)
