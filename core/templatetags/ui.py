"""Small helpers for the shared components in templates/components/ (docs/DESIGN.md)."""

from urllib.parse import urlencode

from django import template
from django.utils.formats import date_format

from accounts.redirects import safe_next

register = template.Library()
# Going back to one of these after logging in would be wrong, or go round in a circle.
ACCOUNT_PAGES = (
    "/accounts/login/",
    "/accounts/register/",
    "/accounts/password/",
    "/accounts/logout/",
)

LONGEST_NEXT = 500  # characters


@register.filter
def first_word(value) -> str:
    """The first name in a full name: "Asha Menon" is "Asha"."""
    return next(iter(str(value or "").split()), "")


@register.simple_tag(takes_context=True)
def next_here(context) -> str:
    """ "?next=<this page>" for a log in or register link (INTEGRATION.md C11). On the log in,
    register and password pages it keeps the next they were opened with. "" without a request."""
    request = context.get("request")
    if request is None:
        return ""
    here = request.get_full_path()
    if len(here) > LONGEST_NEXT:  # such as a very long search: back to the page without it
        here = request.path if len(request.path) <= LONGEST_NEXT else ""
    if here.startswith(ACCOUNT_PAGES):
        here = safe_next(request)
    return f"?{urlencode({'next': here})}" if here else ""


@register.filter
def field_widget(field):
    """Render a form field's widget, linked to its help text and error by aria-describedby.

    The ids match those used by templates/components/field.html.
    """
    described_by = []
    if field.help_text:
        described_by.append(f"{field.auto_id}_helptext")
    if field.errors:
        described_by.append(f"{field.auto_id}_error")
    attrs = {}
    if described_by:
        attrs["aria-describedby"] = " ".join(described_by)
    if field.errors:
        attrs["aria-invalid"] = "true"
    return field.as_widget(attrs=attrs)


@register.filter
def float_widget(field):
    """field_widget for a floating-label field (templates/accounts/_float_field.html): a
    placeholder of one space, so CSS can tell an empty box (:placeholder-shown) and keep the
    label inside it until the box has focus or a value."""
    described_by = []
    if field.help_text:
        described_by.append(f"{field.auto_id}_helptext")
    if field.errors:
        described_by.append(f"{field.auto_id}_error")
    attrs = {"placeholder": " "}
    if described_by:
        attrs["aria-describedby"] = " ".join(described_by)
    if field.errors:
        attrs["aria-invalid"] = "true"
    return field.as_widget(attrs=attrs)


@register.filter(expects_localtime=True)
def short_time(value) -> str:
    """The order timelines' date and time, in India's time: "23 Dec 2026, 5:37 pm"."""
    if not value:
        return ""
    return f"{date_format(value, 'j M Y, g:i')} {'am' if value.hour < 12 else 'pm'}"


@register.filter
def is_checkbox(field) -> bool:
    return getattr(field.field.widget, "input_type", None) == "checkbox"


@register.filter
def elided_pages(page_obj):
    """Page numbers for components/pagination.html, with "…" for the gaps."""
    return page_obj.paginator.get_elided_page_range(page_obj.number, on_each_side=1, on_ends=1)
