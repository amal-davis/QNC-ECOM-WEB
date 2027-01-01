"""With SHOW_SAMPLE_CONTENT False (production), no page may show a sample label, a sample price, a
sample offer or a sample picture. Every URL of the store is listed here: a new page fails the
test until it is added."""

import re

import pytest
from django.urls import URLResolver, get_resolver

from catalog import sample
from catalog.search import search
from core.home_sample import picture
from core.launch import DECORATIVE_SLOTS, picture_slots
from core.nav_sample import subcategories
from core.tests.test_ui import fill_settings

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
    "orders:history": ["/accounts/orders/"],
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

SHOP = {
    "address_line1": "12 Example Road",
    "city": "Kochi",
    "pincode": "682001",
    "phone": "+914840000000",
    "whatsapp_number": "+919400000000",
    "email": "shop@example.com",
}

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
@pytest.mark.parametrize("filled", [False, True])
def test_nothing_sample_shows(client, settings, django_capture_on_commit_callbacks, path, filled):
    """With blank site settings, then filled in: the showroom shows only with an address."""
    settings.SHOW_SAMPLE_CONTENT = False
    settings.DEBUG = False
    if filled:
        with django_capture_on_commit_callbacks(execute=True):
            fill_settings(**SHOP)
    raw = client.get(path, follow=True).content.decode()
    assert "images/sample" not in raw and "images/home" not in raw, path
    assert "pic-empty" not in raw, f"{path}: a grey box in place of a picture"
    html = visible(raw)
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
    assert "images/sample" in client.get("/").content.decode()


def test_no_sample_picture_without_sample_content(settings):
    settings.SHOW_SAMPLE_CONTENT = False
    assert picture("showroom.jpg") is None


def test_no_style_or_script_has_a_sample_picture(settings):
    files = [*settings.BASE_DIR.glob("static/css/*.css"), *settings.BASE_DIR.glob("static/js/*.js")]
    assert files
    for file in files:
        assert not re.search(r"images/sample/[\w-]+\.\w+", file.read_text(encoding="utf-8")), file


# The page's name in launch_check's list of photos.
SLOT_PAGES = {
    "/": "Home page",
    "/home-interior/": "Home interior",
    "/contact/": "Contact",
    "/about/": "About us",
    "/track/": "Track your order",
    **{path: path for path in PATHS["content:home_interior_room"]},
    **{f"/{p}/": "Policy pages" for p in ("terms", "warranty", "privacy-policy")},
}


@pytest.mark.django_db
def test_launch_check_has_every_page_with_a_sample_picture(client, settings):
    """A page that shows a sample picture must be in the list of photos to ask for. The shop's
    pages show product photos, listed once for all products."""
    settings.SHOW_SAMPLE_CONTENT = True
    listed = {page for page, _what in [*picture_slots(), *DECORATIVE_SLOTS]}
    skip = ("catalog:", "cart:", "orders:checkout", "orders:pay", "ui_preview")
    for name, paths in PATHS.items():
        if name.startswith(skip):
            continue
        for path in paths:
            html = client.get(path, follow=True).content.decode()
            body = html[html.index("<main") : html.index("</main>")]
            if "images/sample" in body or "images/home" in body:
                page = SLOT_PAGES.get(path.split("?")[0], "Policy pages")
                assert page in listed, path
    menu = [what for page, what in picture_slots() if page == "Menu"]
    header = client.get("/").content.decode()
    header = header[: header.index("<main")]
    assert len(menu) == header.count('class="mega__picture"') > 0


def test_search_follows_the_setting(settings):
    """The search keeps its words in memory. A search with samples off must not empty it for the
    sample site, nor the other way round."""
    for show in (False, True, False, True):
        settings.SHOW_SAMPLE_CONTENT = show
        assert bool(search("sofa").slugs) is show
