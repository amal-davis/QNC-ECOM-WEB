"""Small helpers for the shared components in templates/components/ (docs/DESIGN.md)."""

from django import template

register = template.Library()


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


@register.filter
def is_checkbox(field) -> bool:
    return getattr(field.field.widget, "input_type", None) == "checkbox"


@register.filter
def elided_pages(page_obj):
    """Page numbers for components/pagination.html, with "…" for the gaps."""
    return page_obj.paginator.get_elided_page_range(page_obj.number, on_each_side=1, on_ends=1)
