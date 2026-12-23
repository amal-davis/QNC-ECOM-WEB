"""The Home interior pages (PRD pages 4 and 5, docs/DESIGN.md section 8.12) and their enquiry
form. Each page posts the form to itself.

SAMPLE MODE, until S2 adds the Enquiry model: with SHOW_SAMPLE_CONTENT True the form is checked
like the real one, but nothing is saved or sent and the page says so. With it False there is no
form, only ways to contact QNC, so no enquiry is ever lost."""

import json

from django.conf import settings
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from accounts import ratelimit
from content import interiors
from content.forms import EnquiryForm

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


def _page(request, template, content, room_key):
    form, sent = None, False
    if settings.SHOW_SAMPLE_CONTENT:
        if request.method == "POST":
            form = EnquiryForm(request.POST)
            if _accept(request, form):
                request.session[SENT] = request.path
                return redirect(f"{request.path}#enquiry")
        else:
            form = EnquiryForm(initial={"room": room_key})
            sent = request.session.get(SENT) == request.path
            if sent:
                del request.session[SENT]
    elif request.method == "POST":
        return redirect(f"{request.path}#enquiry")

    page = content()
    crumbs = [{"label": "Home", "url": reverse("home")}]
    if room_key:
        crumbs.append({"label": "Home interior", "url": reverse("content:home_interior")})
    crumbs.append({"label": page["title"]})
    return render(
        request,
        template,
        {
            "page": page,
            "form": form,
            "sent": sent,
            "crumbs": crumbs,
            "canonical": request.build_absolute_uri(request.path),
            "breadcrumb_json": _breadcrumb_json(request, crumbs),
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
    # "<" escaped, so no value can close the script.
    return json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
