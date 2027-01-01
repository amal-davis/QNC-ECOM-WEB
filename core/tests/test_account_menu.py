"""The header's account icon and menu, the order history page, and the rule that no visitor's page
is cached for another (docs/DESIGN.md "Account menu" and §8.17). tools/motion_check.py tries the
menu in a real browser with a mouse, a keyboard and a phone."""

import re
from pathlib import Path

import pytest
from django.conf import settings as django_settings
from django.contrib.auth import get_user_model
from django.test import Client, override_settings

from core.templatetags.ui import first_word
from orders import sample

BASE_DIR = Path(django_settings.BASE_DIR)
HISTORY = "/accounts/orders/"


@pytest.fixture
def user(db):
    return get_user_model().objects.create_user(
        "asha@example.com", "teak-almirah-42", first_name="Asha Menon"
    )


def html_of(response):
    return response.content.decode()


def menu_of(html):
    return re.search(r'<div class="account-menu".*?</ul>\s*</div>\s*</div>', html, re.S)[0]


def items(menu):
    return re.findall(r'class="account-menu__item" role="menuitem"[^>]*>([^<]+)<', menu)


def read(path):
    return (BASE_DIR / path).read_text(encoding="utf-8")


def css():
    return " ".join(read("static/css/base.css").split())


# ---------- The icon and its menu ----------


@pytest.mark.django_db
def test_signed_out_icon_and_menu(client):
    menu = menu_of(html_of(client.get("/shop/sofas/?page=2")))
    button = re.search(r"<button.*?</button>", menu, re.S)[0]
    assert 'aria-label="Account"' in button
    assert 'aria-haspopup="menu" aria-expanded="false" aria-controls="site-account"' in button
    assert re.sub(r"<[^>]+>", "", button).strip() == ""  # the icon only: no text
    assert "account-menu__dot" not in button
    assert 'id="site-account" hidden' in menu
    assert items(menu) == ["Sign in", "Create an account", "Track an order"]
    here = "?next=%2Fshop%2Fsofas%2F%3Fpage%3D2"  # the full page, without JavaScript
    assert f'href="/accounts/login/{here}" data-auth-open>Sign in' in menu
    assert f'href="/accounts/register/{here}" data-auth-open>Create an account' in menu
    assert 'href="/track/">Track an order' in menu
    assert "<form" not in menu and "Hi" not in re.findall(r">([^<]*)<", menu)


@pytest.mark.django_db
def test_signed_in_icon_and_menu(client, user):
    client.force_login(user)
    html = html_of(client.get("/"))
    menu = menu_of(html)
    button = re.search(r"<button.*?</button>", menu, re.S)[0]
    assert 'aria-label="Account, signed in as Asha"' in button
    assert '<span class="account-menu__dot"></span>' in button
    assert re.sub(r"<[^>]+>", "", button).strip() == ""
    assert '<p class="account-menu__hello">Hi, Asha</p>' in menu  # not a link
    assert items(menu) == ["Order history", "Track an order", "Log out"]
    assert f'href="{HISTORY}">Order history' in menu
    assert "data-auth-open" not in html
    # Log out: a POST form with its CSRF token.
    form = re.search(r"<form.*?</form>", menu, re.S)[0]
    assert '<form method="post" action="/accounts/logout/">' in form
    assert 'name="csrfmiddlewaretoken"' in form and 'type="submit">Log out</button>' in form
    # The drawer agrees with the menu.
    drawer = html[html.index('<ul class="drawer-tiles">') :].split("</ul>")[0]
    assert f'href="{HISTORY}"' in drawer and ">Orders</span>" in drawer


@pytest.mark.django_db
def test_no_account_words_beside_the_icon(client, user):
    for signed_in in (False, True):
        if signed_in:
            client.force_login(user)
        header = html_of(client.get("/")).split("</header>")[0]
        labels = re.findall(r'class="site-header__label">([^<]*)<', header)
        assert labels == ["Cart"]


@pytest.mark.django_db
def test_log_out_needs_csrf_and_says_so(user):
    strict = Client(enforce_csrf_checks=True)
    strict.force_login(user)
    assert strict.post("/accounts/logout/").status_code == 403
    token = re.search(r'csrfmiddlewaretoken" value="([^"]+)"', html_of(strict.get("/")))[1]
    response = strict.post("/accounts/logout/", {"csrfmiddlewaretoken": token}, follow=True)
    assert response.redirect_chain == [("/", 302)]
    html = html_of(response)
    assert "You&#x27;ve signed out." in html
    assert items(menu_of(html))[0] == "Sign in"


@pytest.mark.django_db
def test_the_name_is_escaped_and_may_be_missing(client, user):
    user.first_name = "<script>alert(1)</script> Menon"
    user.save()
    client.force_login(user)
    html = html_of(client.get("/"))
    assert "<script>alert(1)" not in html
    assert "Hi, &lt;script&gt;alert(1)&lt;/script&gt;</p>" in html
    user.first_name = ""
    user.save()
    menu = menu_of(html_of(client.get("/")))
    assert 'aria-label="Account, signed in"' in menu and ">Hi</p>" in menu
    assert first_word("  Asha  Menon ") == "Asha" and first_word(None) == ""


@pytest.mark.django_db
def test_sign_in_never_leads_back_to_an_account_page(client):
    for path in ("/accounts/login/", "/accounts/register/", "/accounts/password/reset/"):
        assert 'href="/accounts/login/" data-auth-open>Sign in' in html_of(client.get(path)), path
    html = html_of(client.get("/accounts/login/?next=/checkout/"))
    assert 'href="/accounts/login/?next=%2Fcheckout%2F" data-auth-open>Sign in' in html
    html = html_of(client.get("/accounts/login/?next=https://evil.example/"))
    assert "evil.example" not in menu_of(html)


@pytest.mark.django_db
def test_a_very_long_address_is_not_copied_into_the_links(client):
    menu = menu_of(html_of(client.get("/shop/search/?q=" + "w" * 5000)))
    assert 'href="/accounts/login/?next=%2Fshop%2Fsearch%2F" data-auth-open>Sign in' in menu


@pytest.mark.django_db
def test_the_editor_page_has_the_same_menu(rf, user):
    from django.template.loader import render_to_string

    request = rf.get("/planner/?room=kitchen")
    request.user = user
    menu = menu_of(render_to_string("base_fullscreen.html", request=request))
    assert 'id="slim-account"' in menu
    assert items(menu) == ["Order history", "Track an order", "Log out"]


# ---------- The script and the styles ----------


def test_script_opens_on_hover_click_and_keys():
    js = read("static/js/site.js")
    part = js[js.index("/* ---------- Account menu") : js.index("/* ---------- Search row")]
    # Hover: not touch, from 901 px, with the mega menu's delays.
    assert 'if (event.pointerType === "touch" || !desktop.matches) return;' in part
    assert "window.setTimeout(open, OPEN_DELAY)" in part and "}, CLOSE_DELAY);" in part
    assert "var OPEN_DELAY = 120;" in js and "var CLOSE_DELAY = 250;" in js
    assert 'toggle.addEventListener("click"' in part
    assert "openAt(0); // Enter or Space" in part
    for key in ("ArrowDown", "ArrowUp", "Home", "End", "Tab"):
        assert f'event.key === "{key}"' in part, key
    # Escape and a click outside: the header's shared rules.
    assert 'if (event.key !== "Escape" || !openMenu) return;' in js
    assert "if (!openMenu || openMenu.item.contains(event.target)) return;" in js
    # The phone's Back button.
    assert "window.history.pushState({ qncAccountMenu: true }" in part
    assert 'window.addEventListener("popstate"' in part


def test_one_header_menu_is_open_at_a_time():
    """Both menus go through openPanel, which closes the one that is open, and share openMenu."""
    js = read("static/js/site.js")
    assert js.count("function openPanel(menu)") == 1 and js.count("var openMenu = null;") == 1
    opening = js[js.index("function openPanel(menu)") :].split("\n  }\n")[0]
    assert "if (openMenu) hidePanel(openMenu);" in opening
    for setup in ("function setUpMegaItem(item)", "function setUpAccountMenu(item)"):
        assert "openPanel(menu);" in js[js.index(setup) :].split("\n  }\n\n")[0], setup


def test_pop_up_opens_from_the_menu_and_gives_focus_back_to_the_icon():
    js = read("static/js/account.js")
    assert 'opener = accountMenu.querySelector("[data-account-toggle]");' in js
    assert "if (event.defaultPrevented && event.target.closest(" in read("static/js/site.js")


def test_menu_styles():
    rules = css()
    mega = re.search(r"\.mega \{([^}]*)\}", rules)[1]
    panel = re.search(r"\.account-menu__panel \{([^}]*)\}", rules)[1]
    for part in ("border-top", "background", "box-shadow"):  # the mega menu's own
        value = re.search(rf"{part}: [^;]+;", mega)[0]
        assert value in panel, value
    assert ".account-menu__panel.is-opening, .mega.is-opening { animation: mega-in" in rules
    assert ".account-menu__panel::before { position: absolute;" in rules  # the bridge
    phone = rules[rules.index("@media (max-width: 56.25em) { /* 900 px */ .account-menu {") :]
    assert "inset: 100% 0 auto; width: auto;" in phone.split("@media (prefers")[0]
    assert "min-height: max(3rem, 48px);" in phone.split("@media (prefers")[0]
    assert ".no-js .account-menu:is(:hover, :focus-within) .account-menu__panel" in rules


# ---------- Order history ----------


@pytest.mark.django_db
def test_history_needs_a_log_in(client):
    response = client.get(HISTORY)
    assert response.status_code == 302
    assert response["Location"] == f"/accounts/login/?next={HISTORY}"


@pytest.mark.django_db
def test_history_lists_the_sample_orders_newest_first(client, user, settings):
    settings.SHOW_SAMPLE_CONTENT = True
    client.force_login(user)
    response = client.get(HISTORY)
    html = html_of(response)
    assert "<title>Order history | " in html
    assert '<meta name="robots" content="noindex">' in html
    assert len(re.findall(r"<h1\b", html)) == 1
    numbers = re.findall(r'<strong class="code">([^<]+)</strong>', html)
    assert numbers == [f"SAMPLE-ORD/26-27/0900{n}" for n in (1, 2, 3)]
    first = html[html.index('<li class="co-panel co-history__order">') :].split("</li>")[0]
    assert ">In production</h2>" in first and "10 December 2026" in first and "₹" in first
    assert '<span class="co-sample">Sample</span>' in first
    link = re.search(r'href="(/order/[^"]+)">View order', first)[1].replace("&amp;", "&")
    assert numbers[0] in html_of(client.get(link))
    assert "You have no orders yet" not in html


@pytest.mark.django_db
def test_history_is_empty_without_samples(client, user, settings):
    settings.SHOW_SAMPLE_CONTENT = True
    client.force_login(user)
    client.get("/cart/")
    session = client.session
    session[sample.SESSION_KEY] = {o["uuid"]: o for o in sample.fixed_orders()[:1]}
    session.save()
    settings.SHOW_SAMPLE_CONTENT = False  # production, even with sample orders in the session
    html = html_of(client.get(HISTORY))
    assert "You have no orders yet" in html and "SAMPLE-ORD" not in html
    assert '<a class="btn btn--dark" href="/shop/">Start shopping</a>' in html


# ---------- No page is cached for another visitor ----------


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/", "/shop/", "/cart/", "/contact/", HISTORY, "/no-such-page/"])
def test_signed_in_pages_are_never_stored(client, user, path):
    client.force_login(user)
    response = client.get(path)
    assert "Hi, Asha" in html_of(response)
    assert "Cookie" in response["Vary"]
    assert "no-store" in response["Cache-Control"] and "private" in response["Cache-Control"]
    assert "public" not in response["Cache-Control"]


@pytest.mark.django_db
def test_signed_out_pages_vary_by_cookie(client):
    response = client.get("/")
    assert "Cookie" in response["Vary"]
    assert "Hi, " not in menu_of(html_of(response))
    with override_settings(SHOW_SAMPLE_CONTENT=False):
        assert "Cookie" in client.get("/shop/")["Vary"]


def test_docs():
    design, prd = read("docs/DESIGN.md"), read("docs/PRD.md")
    assert "### Account menu (" in design and "### 8.17 Order history" in design
    row = next(line for line in prd.splitlines() if "| Order history |" in line)
    assert "`/accounts/orders/`" in row and "S3" in row
    assert "### Order history (S3)" in read("docs/DATA_MODEL.md")
