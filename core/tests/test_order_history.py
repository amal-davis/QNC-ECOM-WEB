"""The order history page, /accounts/orders/ (docs/DESIGN.md §8.17, PRD page 21 and ACC-07)."""

import html as html_lib
import re
import time
from pathlib import Path
from unittest import mock

import pytest
from django.conf import settings as django_settings
from django.contrib.auth import get_user_model
from django.test import Client

from cart import session_cart
from orders import sample, status
from orders.links import order_url

BASE_DIR = Path(django_settings.BASE_DIR)
HISTORY = "/accounts/orders/"


def make_user(email="asha@example.com", name="Asha Menon"):
    return get_user_model().objects.create_user(email, "teak-almirah-42", first_name=name)


@pytest.fixture(autouse=True)
def samples(settings):
    settings.SHOW_SAMPLE_CONTENT = True


@pytest.fixture
def user(db):
    return make_user()


@pytest.fixture
def shopper(client, user):
    client.force_login(user)
    return client


def get(client, query=""):
    response = client.get(HISTORY + query)
    assert response.status_code == 200
    return response.content.decode()


def cards(html):
    return re.findall(r"<article.*?</article>", html, re.S)


def numbers(html):
    return re.findall(r'class="code" id="number-[^"]+">([^<]+)<', html)


def text(part):
    return " ".join(html_lib.unescape(re.sub(r"<[^>]+>", " ", part)).split())


def badge(card):
    """(tone, word) of the card's status badge, which must have an icon."""
    found = re.search(
        r'<span class="badge( badge--\w+)? badge--icon"><svg.*?</svg>([^<]+)<', card, re.S
    )
    return (found[1] or "neutral").split("--")[-1], found[2].strip()


def buttons(card):
    found = re.findall(r'<a class="btn btn--(\w+)" href="([^"]+)">([^<]+)<', card)
    return [(label, kind, html_lib.unescape(url)) for kind, url, label in found]


def order_like(user, **changes):
    """One of the user's sample orders, changed."""
    return {**sample.user_orders(user)[0], **changes}


def show(monkeypatch, client, *orders):
    monkeypatch.setattr(sample, "history", lambda session, user: list(orders))
    return get(client)


# ---------- Who sees what ----------


@pytest.mark.django_db
def test_needs_a_log_in(client):
    response = client.get(HISTORY)
    assert response.status_code == 302
    assert response["Location"] == f"/accounts/login/?next={HISTORY}"
    response = client.get(HISTORY + "?page=2")
    assert response["Location"] == f"/accounts/login/?next={HISTORY}%3Fpage%3D2"


def test_only_the_users_own_orders(shopper, user):
    other = make_user("rahul@example.com", "Rahul Nair")
    theirs = Client()
    theirs.force_login(other)
    mine = {order["uuid"] for order in sample.history(shopper.session, user)}
    others = {order["uuid"] for order in sample.history(theirs.session, other)}
    assert len(mine) == len(others) == 24 and not mine & others
    # An order of someone else's, even if it were in this session, is left out; so are the three
    # fixed samples, which belong to invented customers.
    session = shopper.session
    session[sample.SESSION_KEY] = {
        "a": order_like(user, uuid="a", user_id=other.pk),
        "b": {key: value for key, value in order_like(user, uuid="b").items() if key != "user_id"},
        "c": order_like(user, uuid="c"),
    }
    session.save()
    found = [order["uuid"] for order in sample.history(shopper.session, user)]
    assert "c" in found and "a" not in found and "b" not in found and len(found) == 25
    assert not {order["uuid"] for order in sample.fixed_orders()} & set(found)


def test_every_view_order_link_opens_that_order(shopper):
    for card in cards(get(shopper)):
        for label, _kind, url in buttons(card):
            html = shopper.get(url).content.decode()
            assert numbers(card)[0] in html and "Thank you" not in html, label


def test_tracking_finds_the_users_own_sample_order(shopper, user):
    order = sample.user_orders(user)[20]
    data = {"number": order["number"], "contact": user.email}
    assert order["uuid"] in shopper.post("/track/", data)["Location"]


def test_empty_on_production(shopper, user, settings):
    session = shopper.session
    session[sample.SESSION_KEY] = {"c": order_like(user, uuid="c")}
    session.save()
    settings.SHOW_SAMPLE_CONTENT = False  # even with a sample order in the session
    html = get(shopper)
    assert "You have no orders yet" in html and "SAMPLE-" not in html and not cards(html)
    assert '<a class="btn btn--dark" href="/shop/">Start shopping</a>' in html
    assert '<a class="btn btn--secondary" href="/track/">Track an order</a>' in html
    assert '<p class="co-band__note">0 orders</p>' in html
    assert "Showing" not in html and "images/sample" not in html


def test_noindex_and_never_shared(shopper):
    response = shopper.get(HISTORY)
    assert '<meta name="robots" content="noindex">' in response.content.decode()
    control = response["Cache-Control"]
    assert "no-store" in control and "private" in control and "public" not in control
    assert "Cookie" in response["Vary"]


# ---------- Order and pages ----------


def test_newest_first_then_by_number(shopper, user, monkeypatch):
    found = [n for page in (1, 2, 3) for n in numbers(get(shopper, f"?page={page}"))]
    assert found == [f"SAMPLE-ORD/26-27/{n:05d}" for n in range(8024, 8000, -1)]
    # The same moment, written in two time zones: the higher number first.
    old, new = (
        order_like(user, number=f"SAMPLE-ORD/26-27/0700{n}", placed_at=at)
        for n, at in ((1, "2026-12-01T10:00:00+05:30"), (2, "2026-12-01T04:30:00+00:00"))
    )
    monkeypatch.setattr(sample, "user_orders", lambda user: [old, new])
    assert sample.history(None, user) == [new, old]


@pytest.mark.parametrize(
    ("query", "count", "showing", "first"),
    [
        ("", 10, "Showing 1–10 of 24 orders", "08024"),
        ("?page=2", 10, "Showing 11–20 of 24 orders", "08014"),
        ("?page=3", 4, "Showing 21–24 of 24 orders", "08004"),
        ("?page=99", 4, "Showing 21–24 of 24 orders", "08004"),
        ("?page=abc", 10, "Showing 1–10 of 24 orders", "08024"),
        ("?page=", 10, "Showing 1–10 of 24 orders", "08024"),
    ],
)
def test_ten_a_page(shopper, query, count, showing, first):
    html = get(shopper, query)
    assert len(cards(html)) == count
    assert showing in html and '<p class="co-band__note">24 orders</p>' in html
    assert numbers(html)[0].endswith(first)
    # The shop's pagination; the page number is not in the title.
    assert '<nav class="pagination" aria-label="Pagination">' in html
    title = re.search(r"<title>(.*?)</title>", html, re.S)[1]
    assert title.startswith("Order history | ") and not re.search(r"\d", title)
    assert len(re.findall(r"<h1\b", html)) == 1


def test_one_order(shopper, user, monkeypatch):
    html = show(monkeypatch, shopper, order_like(user))
    assert "Showing 1 of 1 order<" in html and '<p class="co-band__note">1 order</p>' in html
    assert 'class="pagination"' not in html


# ---------- The card ----------


@pytest.mark.parametrize(
    ("state", "made", "tone", "word", "step"),
    [
        ("pending_payment", False, "note", "Pending payment", "Step 1 of 5: Order placed"),
        ("confirmed", False, "neutral", "Confirmed", "Step 2 of 5: Confirmed"),
        ("processing", True, "amber", "In production", "Step 3 of 5: In production"),
        ("processing", False, "amber", "Being prepared", "Step 3 of 5: Being prepared"),
        ("dispatched", False, "navy", "Dispatched", "Step 4 of 5: Dispatched"),
        ("delivered", False, "success", "Delivered", None),
        ("cancelled", False, "error", "Cancelled", None),
    ],
)  # fmt: skip
def test_each_status(shopper, user, monkeypatch, state, made, tone, word, step):
    order = order_like(user, status=state, made_to_order=made)
    order["events"] = sample._history_events(status.india_time(order["placed_at"]), state)
    card = cards(show(monkeypatch, shopper, order))[0]
    assert badge(card) == (tone, word)  # colour, an icon and the word
    if step:
        assert step in card
        assert card.count('aria-current="step"') == 1 and card.count("co-dots__step ") == 5
    else:
        assert "co-dots" not in card and "Step " not in card
    # One action, whatever the status.
    assert buttons(card) == [("View order", "dark", f"/order/{order['uuid']}/")]
    # Only dates that happened.
    words = text(card)
    assert ("Dispatched on " in words) == (state in ("dispatched", "delivered"))
    assert ("Delivered on " in words) == (state == "delivered")
    assert not re.search(r"expect|estimat|arriv|by \d", words, re.I)


def test_every_status_is_on_the_first_page(shopper):
    words = {badge(card)[1] for card in cards(get(shopper))}
    assert words == {
        "Pending payment", "Confirmed", "In production", "Being prepared", "Dispatched",
        "Delivered", "Cancelled",
    }  # fmt: skip
    lines = {len(lines) for _day, _hour, _status, lines in sample.HISTORY}
    assert lines == {1, 2, 3, 4, 5, 6}


def test_dates_are_indias(shopper, user, monkeypatch):
    order = order_like(
        user,
        status="delivered",
        placed_at="2026-12-22T19:00:00+00:00",  # 12:30 am on the 23rd in India
        events=[
            {"status": "dispatched", "at": "2026-12-26T18:31:00+00:00"},
            {"status": "delivered", "at": "2026-12-31T18:29:00+00:00"},
        ],
    )
    words = text(cards(show(monkeypatch, shopper, order))[0])
    assert "Ordered 23 Dec 2026" in words
    assert "Dispatched on 27 Dec 2026" in words and "Delivered on 31 Dec 2026" in words


def test_number_items_total_and_names(shopper, user):
    card = next(c for c in cards(get(shopper)) if numbers(c)[0].endswith("08019"))
    order = next(o for o in sample.user_orders(user) if o["number"].endswith("08019"))
    assert f'aria-labelledby="order-{order["uuid"]}"' in card
    assert f'<h2 class="co-order__title" id="order-{order["uuid"]}">' in card
    assert f'data-copy="number-{order["uuid"]}"' in card  # the tracking page's Copy button
    words = text(card)
    assert "8 items ₹" in words and "incl. GST" in words
    assert "Three door steel almirah with panelled doors" in words and "and 4 more" in words


@pytest.mark.parametrize(("lines", "tiles", "more"), [(1, 1, 0), (3, 3, 0), (4, 3, 1), (6, 3, 3)])
def test_thumbnails_and_the_more_tile(shopper, user, monkeypatch, lines, tiles, more):
    order = next(o for o in sample.user_orders(user) if len(o["items"]) == lines)
    card = cards(show(monkeypatch, shopper, order))[0]
    assert card.count("<img") == tiles
    assert card.count("co-order__tile--more") == bool(more)
    if more:
        assert f'co-order__tile--more">+{more}</span>' in card


def test_missing_pictures(shopper, user, monkeypatch):
    """A plain navy tile with the product type's icon, and a box for a product that has gone."""
    order = next(o for o in sample.user_orders(user) if len(o["items"]) == 1)  # a sofa
    monkeypatch.setattr(session_cart, "picture", lambda *args: None)
    card = cards(show(monkeypatch, shopper, order))[0]
    assert "<img" not in card and "pic-empty" not in card
    assert 'co-order__tile co-order__tile--plain"><svg' in card
    icons = (BASE_DIR / "templates/includes/icon.html").read_text(encoding="utf-8")
    from catalog.sample import CATEGORIES

    for name in [f"type-{slug}" for slug in CATEGORIES] + ["box"]:
        assert f'name == "{name}" %}}<' in icons
    sofa = re.search(r'name == "type-sofas" %}(.*?)\{%', icons)[1]
    assert sofa in card
    order["items"] = [{"sku": "GONE-0001-STD", "quantity": 1, "line_total": "100.00"}]
    card = cards(show(monkeypatch, shopper, order))[0]
    assert "co-order__tile--plain" in card and "co-order__names" not in card


# ---------- The order page ----------


def order_page(client, monkeypatch, order):
    monkeypatch.setattr(sample, "find", lambda session, order_uuid, user=None: order)
    response = client.get(order_url(order["uuid"]))
    assert response.status_code == 200
    return response.content.decode()


@pytest.mark.parametrize(
    ("state", "made", "word", "say"),
    [
        ("pending_payment", False, "Pending payment", "Payment is pending."),
        ("confirmed", False, "Confirmed", "Your payment is received and your order is confirmed."),
        ("processing", True, "In production", "Your made-to-order items are being made."),
        ("processing", False, "Being prepared", "We're getting your order ready."),
        ("dispatched", False, "Dispatched", "Your order was dispatched on 10 April 2026."),
        ("delivered", False, "Delivered", "Your order was delivered on 13 April 2026."),
        ("cancelled", False, "Cancelled", "This order was cancelled on 7 April 2026."),
    ],
)
def test_one_order_page_for_every_status(shopper, user, monkeypatch, state, made, word, say):
    order = order_like(user, status=state, made_to_order=made)
    order["events"] = sample._history_events(status.india_time(order["placed_at"]), state)
    html = order_page(shopper, monkeypatch, order)
    main = html[html.index("<main") : html.index("</main>")]
    words = text(main)
    assert '<h1 class="co-band__title">Order details</h1>' in main and main.count("<h1") == 1
    assert f"Status: {word}" in " ".join(words.split()) and say in words
    assert "Thank you" not in main and "co-done" not in main and "co-track" not in main
    # The line, with the real dates, but not for a cancelled order.
    if state == "cancelled":
        assert "co-progress" not in main
    else:
        assert main.count('<li class="co-progress__step') == 5
        assert main.count('aria-current="step"') == 1
        assert ("10 Apr 2026" in main) == (state in ("dispatched", "delivered"))
        assert ("13 Apr 2026" in main) == (state == "delivered")
    assert "6 April 2026" in main and order["number"] in main
    # The lines and the totals, with the GST. "Paid" only when it is.
    assert "Three seater fabric sofa" in words and "CGST" in words and "SGST" in words
    assert "Billing address" in words and "Same as delivery address" in words
    total = "Total including GST" if state == "pending_payment" else "Total paid"
    assert total in words
    assert ("Payment pending" in words) == (state == "pending_payment")
    assert bool(re.search(r"</svg>\s*Paid</span>", main)) == (
        state not in ("pending_payment", "cancelled")
    )
    assert "/checkout/pay/" not in main  # nothing to pay with until S3
    assert '<a href="/accounts/orders/">Order history</a>' in main
    assert '<meta name="robots" content="noindex">' in html


def test_the_order_page_of_someone_else_has_no_history_link(client, user):
    """A signed link opened without an account: one of the fixed samples."""
    html = client.get(order_url(sample.fixed_orders()[1]["uuid"])).content.decode()
    main = html[html.index("<main") : html.index("</main>")]
    assert "Order details" in main and "/accounts/orders/" not in main and "Thank you" not in main


def test_who_can_open_an_order(shopper, user):
    """The owner, signed in, with or without the token. Everyone else gets one 404."""
    uuid = sample.user_orders(user)[3]["uuid"]
    plain = f"/order/{uuid}/"
    with mock.patch("django.core.signing.time.time", return_value=time.time() - 31 * 86400):
        expired = order_url(uuid)
    for link in (plain, order_url(uuid), f"{plain}?t=wrong", expired):
        response = shopper.get(link)
        assert response.status_code == 200 and "Order details" in response.content.decode()
        assert "no-store" in response["Cache-Control"] and "private" in response["Cache-Control"]
    other = Client()
    other.force_login(make_user("rahul@example.com", "Rahul Nair"))
    unknown = "/order/00000000-0000-4000-8000-000000000000/"
    for client in (other, Client()):
        pages = [client.get(link) for link in (plain, f"{plain}?t=wrong", expired, unknown)]
        assert {page.status_code for page in pages} == {404}
        bodies = {re.search(r"<main.*?</main>", p.content.decode(), re.S)[0] for p in pages}
        assert len(bodies) == 1 and "08004" not in bodies.pop()  # the same page: nothing is told


def test_another_users_order_in_the_same_browser_needs_its_token(shopper, user):
    """An order in this session that is not this user's: the token decides, as before."""
    other = make_user("rahul@example.com", "Rahul Nair")
    theirs = sample.user_orders(other)[0]
    session = shopper.session
    session[sample.SESSION_KEY] = {theirs["uuid"]: theirs}
    session.save()
    assert shopper.get(f"/order/{theirs['uuid']}/").status_code == 404
    assert shopper.get(order_url(theirs["uuid"])).status_code == 200


def test_a_valid_token_still_works_signed_out(db):
    uuid = sample.fixed_orders()[1]["uuid"]
    assert Client().get(order_url(uuid)).status_code == 200
    assert Client().get(f"/order/{uuid}/").status_code == 404
    assert Client().get(f"/order/{uuid}/?t=wrong").status_code == 404


def place_an_order(client):
    from core.tests.test_checkout import pay

    client.get("/cart/")
    return pay(client)["Location"]


def test_thank_you_shows_once(shopper):
    link = place_an_order(shopper)
    shopper.head(link)  # a link preview does not use it up
    first = shopper.get(link).content.decode()
    assert "Your order is placed.</h1>" in first and "<title>Order placed | " in first
    again = shopper.get(link).content.decode()  # a reload, Back or a saved link
    assert "Your order is placed." not in again and "Order details</h1>" in again
    assert "<title>Order SAMPLE-ORD/" in again


def test_no_thank_you_from_the_history_or_another_order(shopper, user):
    link = place_an_order(shopper)
    other = shopper.get(order_url(sample.user_orders(user)[0]["uuid"])).content.decode()
    assert "Your order is placed." not in other
    first = cards(get(shopper))[0]  # the new order, before its thank-you page was opened
    url = dict((label, url) for label, _kind, url in buttons(first))["View order"]
    assert url.split("?")[0] == link.split("?")[0]
    assert "Your order is placed." not in shopper.get(url).content.decode()
    assert "Your order is placed." not in shopper.get(link).content.decode()


# ---------- Files ----------


def test_motion_only_when_first_opened(shopper):
    assert '<body class="history-body"' in get(shopper)  # not one of the still pages
    js = (BASE_DIR / "static/js/motion.js").read_text(encoding="utf-8")
    assert '".co-history > li"' in js
    assert 'new URLSearchParams(window.location.search).has("page")' in js
    assert 'if (historyStill && part.parentNode.matches(".co-history")) return false;' in js


def test_docs():
    def read(path):
        return (BASE_DIR / path).read_text(encoding="utf-8")

    assert "### 8.17 Order history" in read("docs/DESIGN.md")
    row = next(line for line in read("docs/PRD.md").splitlines() if "| Order history |" in line)
    assert "`/accounts/orders/`" in row and "S3" in row and "10 a page" in row
    assert "- **PAY-12** (S3) Complete payment per order" in read("docs/PRD.md")
    model = read("docs/DATA_MODEL.md").split("### Order history (S3)")[1].split("###")[0]
    assert "only ever the signed-in user's own" in model
