"""Where login and register send people next (PRD ACC-02, INTEGRATION.md C11).

The whole `next` value is kept, query string included (for example
/planner/?room=kitchen&restore=draft). Only paths on this site are allowed: another host, a
protocol-relative //host, a javascript: link or anything else falls back to the home page.
"""

from django.conf import settings
from django.utils.http import url_has_allowed_host_and_scheme

FIELD = "next"


def safe_next(request, value=None) -> str:
    """`value` (or the request's POST or GET `next`) when it is a same-site path, else ""."""
    if value is None:
        value = request.POST.get(FIELD) or request.GET.get(FIELD) or ""
    value = value.strip()
    if not value or "\\" in value:
        return ""
    if url_has_allowed_host_and_scheme(
        value, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return value
    return ""


def next_or_home(request, value=None) -> str:
    return safe_next(request, value) or settings.LOGIN_REDIRECT_URL
