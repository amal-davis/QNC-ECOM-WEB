"""Checkout, payment, order and tracking pages for the GitHub Pages preview, used by
scripts/build_pages.py.

There is no server on Pages, so a sample customer (Asha Menon, example.com) goes through the
real checkout here, with Django's test client. Each page is kept, and so is each answer the
server gives static/js/checkout.js. scripts/pages_orders.js replays the answers in the browser.

The sample customer and session are written in a transaction that is always rolled back. The
order number is fixed and the tracking limit is not counted, so a build leaves nothing behind.
"""

import re
from unittest import mock

from django.db import transaction
from django.test import Client

from accounts.models import User
from orders import sample
from orders.links import order_url

EMAIL = "asha@example.com"
NUMBER = "SAMPLE-ORD/26-27/00001"
ADDRESS = {
    "name": "Asha Menon",
    "phone": "98765 43210",
    "pincode": "682017",
    "line1": "12/406, Sree Nilayam",
    "line2": "Kaloor Kadavanthra Road",
    "landmark": "Opposite the public library",
    "city": "Kochi",
    "state_code": "32",
}
POSTS = {
    "contact": {"phone": ADDRESS["phone"]},
    "address": ADDRESS,
    "delivery": {},
    "billing": {"same_as_delivery": "on"},
}
JSON = {"HTTP_ACCEPT": "application/json"}

CHECKOUT = "/checkout/"
PAY = "/checkout/pay/"
FAILED = "/checkout/pay/failed/"
TRACK = "/track/"
NOT_FOUND = "/track/not-found/"
STATUS = "/order/sample/status/"


def placed_path(method):
    return f"/order/sample/{method}/"


PAGES = [
    CHECKOUT,
    PAY,
    FAILED,
    TRACK,
    NOT_FOUND,
    STATUS,
    *(placed_path(method) for method in sample.METHODS),
    *(f"/order/sample/{spec['key']}/" for spec in sample.FIXED),
]


def prefill(html):
    """The sample customer's details in the contact and address forms."""

    def fill(form):
        text = form.group(0)
        for name, value in ADDRESS.items():
            text = re.sub(
                rf'<input\b(?=[^>]*\bname="{name}")[^>]*>',
                lambda m, value=value: re.sub(r'\svalue="[^"]*"', "", m.group(0)).replace(
                    "<input", f'<input value="{value}"', 1
                ),
                text,
            )
        text = text.replace(" selected", "")
        return text.replace(
            f'<option value="{ADDRESS["state_code"]}"',
            f'<option value="{ADDRESS["state_code"]}" selected',
        )

    return re.sub(r'<form [^>]*id="co-form-(?:contact|address)".*?</form>', fill, html, flags=re.S)


def _get(client, url, **extra):
    response = client.get(url, **extra)
    if response.status_code != 200:
        raise SystemExit(f"{url} returned {response.status_code}")
    return response


def _answer(response):
    """What checkout.js gets from the server, with the sample details filled in."""
    data = response.json()
    if "steps" in data:
        data["steps"] = prefill(data["steps"])
    return data


def _customer():
    user = User.objects.filter(email=EMAIL).first()
    if user is None:
        user = User(email=EMAIL, first_name=ADDRESS["name"])
        user.set_unusable_password()
        user.save()
    client = Client(HTTP_HOST="localhost")
    client.force_login(user)
    _get(client, "/cart/")  # fills the sample cart
    return client


def _to_review(client):
    """The answers for every step. next[n]: n steps done and the next one open; edit[n][step]:
    n steps done and that one opened again."""
    steps = {"next": [_answer(_get(client, CHECKOUT, **JSON))], "edit": [{}]}
    for step, details in POSTS.items():
        answer = _answer(client.post(CHECKOUT, {"step": step, **details}, **JSON))
        if not answer["ok"]:
            raise SystemExit(f"The sample checkout stopped at {step}")
        steps["next"].append(answer)
        done = list(POSTS)[: len(steps["next"]) - 1]
        steps["edit"].append(
            {key: _answer(_get(client, f"{CHECKOUT}?edit={key}", **JSON)) for key in done}
        )
    steps["terms"] = _answer(client.post(CHECKOUT, {"step": "review"}, **JSON))
    return steps


def render():
    """(pages: path to HTML, the checkout's answers, the orders the tracking form knows)."""
    pages, links = {}, {}
    with (
        transaction.atomic(),
        mock.patch.object(sample, "next_number", return_value=NUMBER),
        mock.patch("orders.views.ratelimit.hit"),
        mock.patch("orders.views.ratelimit.blocked", return_value=False),
    ):
        for method in sample.METHODS:
            client = _customer()
            if method == "upi":
                pages[CHECKOUT] = prefill(_get(client, CHECKOUT).content.decode())
            answers = _to_review(client)
            client.post(CHECKOUT, {"step": "review", "agree": "on"})
            if method == "upi":
                pages[PAY] = _get(client, PAY).content.decode()
                client.post(PAY, {"outcome": "failed", "method": method})
                pages[FAILED] = _get(client, PAY).content.decode()
            placed = client.post(PAY, {"outcome": "paid", "method": method})["Location"]
            pages[placed_path(method)] = _get(client, placed).content.decode()
            uuid = placed.split("/")[2]
            links[uuid] = STATUS
            if STATUS not in pages:
                pages[STATUS] = _get(client, order_url(uuid, status=True)).content.decode()

        visitor = Client(HTTP_HOST="localhost")
        pages[TRACK] = _get(visitor, TRACK).content.decode()
        wrong = {"number": "SAMPLE-ORD/26-27/00099", "contact": EMAIL}
        pages[NOT_FOUND] = visitor.post(TRACK, wrong).content.decode()
        tracked = [
            {"number": NUMBER, "email": EMAIL, "phone": "9876543210", "url": STATUS},
        ]
        for spec, order in zip(sample.FIXED, sample.fixed_orders(), strict=True):
            path = f"/order/sample/{spec['key']}/"
            pages[path] = _get(visitor, order_url(order["uuid"], status=True)).content.decode()
            tracked.append(
                {
                    "number": order["number"],
                    "email": order["email"],
                    "phone": order["phone"][3:],
                    "url": path,
                }
            )
        transaction.set_rollback(True)

    # The confirmation's "Track your order" is a signed link: here, the sample's status page.
    for uuid, path in links.items():
        pages = {
            key: re.sub(rf'"/order/{uuid}/[^"]*"', f'"{path}"', html) for key, html in pages.items()
        }
    missing = set(PAGES) ^ set(pages)
    if missing:
        raise SystemExit(f"Checkout pages missing or not expected: {sorted(missing)}")
    return pages, answers, tracked
