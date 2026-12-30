"""With SHOW_SAMPLE_CONTENT False (production), no page may show a sample label, a sample price or
a sample offer. Every URL of the store is listed here: a new page fails the test until it is
added."""

import re

import pytest
from django.urls import URLResolver, get_resolver

from catalog import sample
from catalog.search import search
from core.nav_sample import subcategories

PATHS = {
    "home": ["/"],
    "catalog:shop": ["/shop/", "/shop/?discount=10&price=1000-20000&sort=price_asc"],
    "catalog:search": ["/shop/search/", "/shop/search/?q=sofa", "/shop/search/?q=red+steel+sofa"],
    "catalog:category": [f"/shop/{slug}/" for slug in sample.CATEGORIES],
    "catalog:subcategory": [f"/shop/{cat}/{sub}/" for cat, sub in subcategories()],
    "catalog:product": [
        "/product/two-door-steel-almirah-with-locker/",
        "/product/three-seater-fabric-sofa-grey/",
    ],
    "catalog:offers": ["/offers/"],
    "catalog:offer": ["/offers/steel-almirahs/"],
    "content:home_interior": ["/home-interior/"],
    "content:home_interior_room": [
        f"/home-interior/{room}/" for room in ("kitchen", "bedroom", "dining", "living-room")
    ],
    "content:about": ["/about/"],
    "content:careers": ["/careers/"],
    "content:contact": ["/contact/", "/contact/?order=ORD/26-27/00001"],
    "content:privacy_policy": ["/privacy-policy/"],
    "content:terms": ["/terms/"],
    "content:refund_policy": ["/refund-policy/"],
    "content:shipping_policy": ["/shipping-policy/"],
    "content:warranty": ["/warranty/"],
    "content:dark_patterns": ["/dark-patterns-certificate/"],
    "cart:cart": ["/cart/", "/cart/?state=empty"],
    "orders:checkout": ["/checkout/"],
    "orders:pay": ["/checkout/pay/"],
    "orders:track": ["/track/"],
    "orders:order": ["/order/00000000-0000-0000-0000-000000000000/?t=x"],
    "accounts:login": ["/accounts/login/"],
    "accounts:register": ["/accounts/register/"],
    "accounts:account": ["/account/"],
    "accounts:password_reset": ["/accounts/password/reset/"],
    "accounts:password_reset_done": ["/accounts/password/reset/sent/"],
    "accounts:password_reset_confirm": ["/accounts/password/reset/MQ/x-y/"],
    "accounts:password_reset_complete": ["/accounts/password/reset/done/"],
    "ui_preview": ["/ui/"],
}
NOT_PAGES = {"healthz", "cart:add", "accounts:logout", None}
NOT_OURS = {"admin", "planner", "planner_api"}

LEAKS = [
    r"₹\s*\d",  # there is no real price yet
    r"\bsamples?\b",
    r"\d+\s*% off",
    r"Text from QNC",
    r"For the client",
    r"offer photo",
    r"31 January 2027",
    r"SAMPLE",
]


def store_names():
    found = set()
    for item in get_resolver().url_patterns:
        if not isinstance(item, URLResolver):
            found.add(item.name)
        elif item.namespace not in NOT_OURS and not str(item.pattern).startswith(
            ("planner", "api")
        ):
            for page in item.url_patterns:
                name = getattr(page, "name", None)
                found.add(f"{item.namespace}:{name}" if item.namespace and name else name)
    return found


def visible(html):
    """What a visitor, a screen reader or a search engine gets: the text, the labels and the
    data in the scripts; not file names such as images/sample/sofa.jpg."""
    html = re.sub(r'\b(?:src|srcset|href|class|content)="[^"]*(?:/static/|sample)[^"]*"', "", html)
    html = re.sub(r"https?://[^\s\"']*|/static/[^\s\"']*", "", html)
    return html


def test_every_page_of_the_store_is_listed():
    assert store_names() - NOT_PAGES == set(PATHS), "Add the new page to PATHS."


@pytest.mark.django_db
@pytest.mark.parametrize(
    "path", [*[p for paths in PATHS.values() for p in paths], "/no-such-page/"]
)
def test_nothing_sample_shows(client, settings, path):
    settings.SHOW_SAMPLE_CONTENT = False
    settings.DEBUG = False
    html = visible(client.get(path, follow=True).content.decode())
    for pattern in LEAKS:
        flags = 0 if pattern.isupper() else re.I
        found = re.search(rf".{{0,60}}{pattern}.{{0,40}}", html, flags)
        assert not found, (path, found and found.group())


@pytest.mark.django_db
def test_the_check_finds_samples(client, settings):
    """The same check fails on the sample site, so it does look at the right thing."""
    settings.SHOW_SAMPLE_CONTENT = True
    html = visible(client.get("/").content.decode())
    for pattern in (r"₹\s*\d", r"\d+\s*% off", r"31 January 2027"):
        assert re.search(pattern, html), pattern


def test_search_follows_the_setting(settings):
    """The search keeps its words in memory. A search with samples off must not empty it for the
    sample site, nor the other way round."""
    for show in (False, True, False, True):
        settings.SHOW_SAMPLE_CONTENT = show
        assert bool(search("sofa").slugs) is show
