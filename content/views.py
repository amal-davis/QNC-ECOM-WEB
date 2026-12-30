"""The Home interior pages (PRD pages 4 and 5, docs/DESIGN.md section 8.12), the Contact page
(PRD page 25, section 8.13) and their enquiry form, the About page (PRD page 2, section 8.16) and
the policy pages (PRD page 26, section 8.15). Each page with the form posts it to itself.

SAMPLE MODE, until S2 adds the Enquiry model: with SHOW_SAMPLE_CONTENT True the form is checked
like the real one, but nothing is saved or sent and the page says so. With it False there is no
form, only ways to contact QNC, so no enquiry is ever lost."""

import json
from urllib.parse import urlencode

from django.conf import settings
from django.http import Http404
from django.shortcuts import redirect, render
from django.templatetags.static import static
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_safe

from accounts import ratelimit
from content import about as about_page
from content import contact as contact_page
from content import interiors
from content.forms import EnquiryForm
from core import policies
from core.home_sample import picture
from core.models import SiteSettings

SENT = "interior_enquiry_sent"  # session: the page to show "not sent" on, once
TOO_MANY = "Too many enquiries. Please wait an hour and try again, or contact us."


@require_http_methods(["GET", "HEAD", "POST"])
def home_interior(request):
    """/home-interior/: the four rooms, the 3D section and the enquiry form."""
    return _page(request, "content/home_interior.html", interiors.hub, room_key="")


@require_http_methods(["GET", "HEAD", "POST"])
def interior_room(request, room):
    """/home-interior/<room>/: kitchen, bedroom, dining or living-room. Others are a 404."""
    found = interiors.room_by_slug(room)
    if found is None:
        raise Http404
    return _page(
        request,
        "content/interior_room.html",
        lambda: interiors.room_page(found),
        room_key=found["key"],
    )


@require_http_methods(["GET", "HEAD", "POST"])
def contact(request):
    """/contact/ (PRD page 25): ways to reach QNC, the showroom and the enquiry form. The order
    pages link here with ?order=<number>, which only starts the message."""
    order = contact_page.order_number(request.GET.get("order"))
    initial = {"message": f"About order {order}: "} if order else {}
    form, sent, answer = _enquiry(request, initial)
    if answer:
        return answer
    site = SiteSettings.load()
    page = contact_page.page(order)
    canonical = request.build_absolute_uri(request.path)
    business = contact_page.business_data(site, canonical)
    return _render(
        request,
        "content/contact.html",
        page,
        [{"label": "Home", "url": reverse("home")}, {"label": page["title"]}],
        form=form,
        sent=sent,
        # Kept through a mistake in the form, so the page comes back the same.
        form_query=f"?{urlencode({'order': order})}" if order else "",
        business_json=_json_ld(business) if business else "",
        grievance=contact_page.grievance(site, request.get_host()),
    )


@require_safe
def about(request):
    """/about/. Without sample content, a 404 until QNC's own text is there (content.about); the
    footer's link follows the same check."""
    if not about_page.is_open():
        raise Http404
    site = SiteSettings.load()
    page = about_page.page(site)
    organization = about_page.organization(
        site,
        request.build_absolute_uri(reverse("home")),
        request.build_absolute_uri(static("images/brand/qnc-logo.png")),
    )
    return _render(
        request,
        "content/about.html",
        page,
        [{"label": "Home", "url": reverse("home")}, {"label": page["title"]}],
        business_json=_json_ld(organization) if organization else "",
    )


@require_safe
def policy(request, key):
    """One policy page (core.policies). Without sample content, a page with anything missing is
    a 404; every link to it is hidden by the same check."""
    found = policies.BY_KEY[key]
    site = SiteSettings.load()
    if not policies.is_open(found, site):
        raise Http404
    page = policies.policy_view(found, site)
    page["image"] = None
    if settings.SHOW_SAMPLE_CONTENT:
        page["image"] = picture(contact_page.PICTURE)
        page["image"]["phone"] = picture(contact_page.PHONE_PICTURE)
    return _render(
        request,
        "content/policy.html",
        page,
        [{"label": "Home", "url": reverse("home")}, {"label": page["title"]}],
        noindex=not page["complete"],
    )


def _page(request, template, content, room_key):
    form, sent, answer = _enquiry(request, {"room": room_key})
    if answer:
        return answer
    page = content()
    crumbs = [{"label": "Home", "url": reverse("home")}]
    if room_key:
        crumbs.append({"label": "Home interior", "url": reverse("content:home_interior")})
    crumbs.append({"label": page["title"]})
    return _render(request, template, page, crumbs, form=form, sent=sent)


def _enquiry(request, initial):
    """The enquiry form of this page: (form, sent, answer). `answer` is a redirect to give
    instead of the page, or None."""
    if not settings.SHOW_SAMPLE_CONTENT:
        if request.method == "POST":
            return None, False, redirect(f"{request.path}#enquiry")
        return None, False, None
    if request.method == "POST":
        form = EnquiryForm(request.POST)
        if _accept(request, form):
            request.session[SENT] = request.path
            return form, False, redirect(f"{request.path}#enquiry")
        return form, False, None
    sent = request.session.get(SENT) == request.path
    if sent:
        del request.session[SENT]
    return EnquiryForm(initial=initial), sent, None


def _render(request, template, page, crumbs, **context):
    return render(
        request,
        template,
        {
            "page": page,
            "crumbs": crumbs,
            "canonical": request.build_absolute_uri(request.path),
            "breadcrumb_json": _breadcrumb_json(request, crumbs),
            **context,
        },
    )


def _accept(request, form) -> bool:
    """True when the enquiry may go ahead. Accepted enquiries count towards the limits per
    phone and per IP address. A bot that fills the honeypot gets the same answer as everyone
    else, and is not counted. S2 saves and sends the enquiry here, except a bot's."""
    if form.is_spam:
        return True
    if not form.is_valid():
        return False
    limits = [
        (ratelimit.ENQUIRY_PHONE, form.cleaned_data["phone"]),
        (ratelimit.ENQUIRY_IP, ratelimit.client_ip(request)),
    ]
    if any(ratelimit.blocked(limit, value) for limit, value in limits):
        form.add_error(None, TOO_MANY)
        return False
    for limit, value in limits:
        ratelimit.hit(limit, value)
    return True


def _breadcrumb_json(request, crumbs) -> str:
    data = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": number,
                "name": crumb["label"],
                "item": request.build_absolute_uri(crumb.get("url") or request.path),
            }
            for number, crumb in enumerate(crumbs, start=1)
        ],
    }
    return _json_ld(data)


def _json_ld(data) -> str:
    # "<" escaped, so no value can close the script.
    return json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
