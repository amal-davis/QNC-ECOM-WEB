"""Checkout, sample payment, the order page and tracking (PRD CHK-01 to CHK-09, PAY-08, ORD-01
to ORD-03; docs/DESIGN.md §8.9 to §8.11). S1: session data only, sample mode."""

import re
import time
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlparse

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail, signing
from django.core.cache import cache
from django.template import Context, Template
from django.test import Client

from accounts.forms import PHONE_ERROR, TOO_MANY
from cart import coupons, session_cart
from catalog import database
from catalog.tests.factory import copy_samples
from core.models import gstin_check_character
from core.tax import calculate_gst
from core.templatetags.money import inr
from orders import checkout as co
from orders import sample, status
from orders.delivery import (
    MADE_TO_ORDER,
    NOT_SERVED,
    SAMPLE_CHARGE,
    DeliveryNotSetUp,
    delivery_quote,
    delivery_tax_line,
)
from orders.forms import (
    GSTIN_STATE_ERROR,
    PIN_ERROR,
    STATE_ERROR,
    TERMS_ERROR,
    AddressForm,
    BillingForm,
)
from orders.links import order_token, order_url, token_ok
from orders.views import (
    NOT_FOUND,
    NOT_FOUND_HELP,
    PAYMENT_FAILED,
    PAYMENT_FAILED_HELP,
    PAYMENT_NOT_READY,
)

BASE_DIR = Path(settings.BASE_DIR)
User = get_user_model()
EMAIL = "asha@example.com"
KERALA = {
    "name": "Asha Menon",
    "phone": "98765 43210",
    "pincode": "682017",
    "line1": "12/406, Sree Nilayam",
    "line2": "Kaloor Kadavanthra Road",
    "landmark": "",
    "city": "Kochi",
    "state_code": "32",
}
KARNATAKA = dict(KERALA, city="Bengaluru", pincode="560038", state_code="29")
NUMBER = re.compile(r"SAMPLE-ORD/\d\d-\d\d/\d{5}")
FIXED_UUIDS = {
    key: str(uuid.uuid5(uuid.NAMESPACE_URL, f"qnc-sample-order-{key}"))
    for key in ("in-production", "dispatched", "delivered")
}


@pytest.fixture(params=["sample", "database"])
def client(request, client, settings, monkeypatch):
    """Every page test here runs twice: on the samples, and on the same products as rows in the
    database, with the sample discounts as their prior prices, and the
    sample cart."""
    if request.param == "database":
        request.getfixturevalue("db")
        settings.CATALOGUE_SOURCE = "database"
        prior = copy_samples(stock=50)
        monkeypatch.setattr(database, "prior_prices", lambda: prior)
        # Only a visitor to the samples starts with the sample cart. These tests begin with it.
        monkeypatch.setattr(session_cart, "starts_filled", session_cart.enabled)
    return client


@pytest.fixture
def user(db):
    return User.objects.create_user(
        EMAIL, "teak-almirah-42", first_name="Asha Menon", phone="+919876543210"
    )


@pytest.fixture
def shopper(client, user):
    """Logged in, with the sample cart."""
    client.force_login(user)
    client.get("/cart/")
    return client


def html_of(response):
    return response.content.decode()


def text(value):
    """As a template writes it: an apostrophe is escaped."""
    return value.replace("'", "&#x27;")


def post(client, step, data=None, **extra):
    return client.post("/checkout/", {"step": step, **(data or {})}, **extra)


def to_review(client, address=KERALA, billing=None):
    post(client, "contact", {"phone": "98765 43210"})
    post(client, "address", address)
    post(client, "delivery")
    post(client, "billing", billing or {"same_as_delivery": "on"})


def pay(client, outcome="paid"):
    to_review(client)
    post(client, "review", {"agree": "on"})
    return client.post("/checkout/pay/", {"outcome": outcome})


def lines_of(client):
    return session_cart.lines(client.session)


def css(name="checkout"):
    return (BASE_DIR / "static" / "css" / f"{name}.css").read_text(encoding="utf-8")


def progress(html):
    """The tracking progress line: [(state, label), ...]."""
    return re.findall(
        r'<li class="co-progress__step is-(\w+)".*?co-progress__name">([^<]+)<', html, re.S
    )


def js():
    return (BASE_DIR / "static" / "js" / "checkout.js").read_text(encoding="utf-8")


# ---------- Getting to checkout ----------


@pytest.mark.django_db
def test_an_empty_cart_goes_to_the_cart(client, user):
    assert client.get("/checkout/")["Location"] == "/cart/"
    client.force_login(user)
    assert client.get("/checkout/")["Location"] == "/cart/"
    answer = client.get("/checkout/", HTTP_ACCEPT="application/json").json()
    assert answer == {"ok": False, "redirect": "/cart/"}
    assert client.get("/checkout/pay/")["Location"] == "/cart/"


@pytest.mark.django_db
def test_logged_out_visitors_log_in_first(client):
    """PRD CHK-01 and D4: checkout needs an account, which can be created on the way."""
    client.get("/cart/")
    html = html_of(client.get("/checkout/"))
    assert "Log in or create an account to check out" in html
    assert (
        '<a class="btn btn--dark co-go" '
        'href="/accounts/login/?next=%2Fcheckout%2F" '
        'aria-haspopup="dialog" data-auth-open>Log in</a>' in html
    )
    assert (
        '<a href="/accounts/register/?next=%2Fcheckout%2F" aria-haspopup="dialog" '
        "data-auth-open>Create an account</a>" in html
    )
    assert 'id="auth-dialog"' in html and "js/account.js" in html  # the pop-up is there
    assert "data-co-steps" not in html and "co-bar" not in html
    assert "data-co-line" not in html  # no step line until the steps can start
    assert "Order summary" in html  # the cart's summary still shows
    response = post(client, "contact", {"phone": "98765 43210"})
    assert response["Location"] == "/accounts/login/?next=%2Fcheckout%2F"
    assert client.get("/checkout/pay/")["Location"] == "/accounts/login/?next=%2Fcheckout%2F"


@pytest.mark.django_db
def test_the_cart_is_kept_through_log_in(client, user):
    client.get("/cart/")
    count = session_cart.count(client.session)
    response = client.post(
        "/accounts/login/",
        {"username": EMAIL, "password": "teak-almirah-42", "next": "/checkout/"},
    )
    assert response["Location"] == "/checkout/"
    assert session_cart.count(client.session) == count
    assert "data-co-steps" in html_of(client.get("/checkout/"))


@pytest.mark.django_db
def test_cart_buttons_go_to_checkout(client):
    html = html_of(client.get("/cart/"))
    assert '<a class="cart-summary__checkout" href="/checkout/" data-cart-checkout>' in html


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/checkout/", "/checkout/pay/", "/track/"])
def test_private_pages_are_noindex_and_no_store(shopper, path):
    to_review(shopper)
    post(shopper, "review", {"agree": "on"})
    response = shopper.get(path)
    assert response.status_code == 200
    assert '<meta name="robots" content="noindex">' in html_of(response)
    assert "no-store" in response["Cache-Control"] and "private" in response["Cache-Control"]


@pytest.mark.django_db
def test_order_pages_are_noindex_and_no_store(shopper):
    response = shopper.get(pay(shopper)["Location"])
    assert '<meta name="robots" content="noindex">' in html_of(response)
    assert "no-store" in response["Cache-Control"]
    status_page = shopper.get(order_url(FIXED_UUIDS["dispatched"], status=True))
    assert "no-store" in status_page["Cache-Control"]
    bad = shopper.get(f"/order/{FIXED_UUIDS['dispatched']}/?t=nope")
    assert bad.status_code == 404 and "no-store" in bad["Cache-Control"]
    assert '<meta name="robots" content="noindex">' in html_of(bad)


@pytest.mark.django_db
def test_every_form_needs_csrf(user):
    strict = Client(enforce_csrf_checks=True)
    strict.force_login(user)
    strict.get("/cart/")
    assert strict.post("/checkout/", {"step": "contact", "phone": "9876543210"}).status_code == 403
    assert strict.post("/checkout/pay/", {"outcome": "paid"}).status_code == 403
    assert strict.post("/track/", {"number": "x", "contact": "y"}).status_code == 403
    html = html_of(strict.get("/checkout/"))
    assert html.count('name="csrfmiddlewaretoken"') >= 1
    page = html_of(strict.get("/track/")).split("</header>")[1]  # after the header's Log out
    assert page.count('name="csrfmiddlewaretoken"') == 1


# ---------- The steps, without JavaScript ----------


@pytest.mark.django_db
def test_steps_open_in_turn_without_javascript(shopper):
    html = html_of(shopper.get("/checkout/"))
    assert '<li class="co-step is-open" id="step-contact" aria-current="step">' in html
    for key in ("address", "delivery", "billing", "review"):
        assert f'<li class="co-step is-waiting" id="step-{key}">' in html
    assert html.count('<div class="co-step__inner"></div>') == 4  # closed cards hold no form
    expected = ["address", "delivery", "billing", "review"]
    steps = [
        ("contact", {"phone": "98765 43210"}),
        ("address", KERALA),
        ("delivery", {}),
        ("billing", {"same_as_delivery": "on"}),
    ]
    for (step, data), following in zip(steps, expected, strict=True):
        response = post(shopper, step, data)
        assert response.status_code == 302
        assert response["Location"] == f"/checkout/#step-{following}"
    html = html_of(shopper.get("/checkout/"))
    assert 'id="step-review" aria-current="step"' in html
    assert html.count('class="co-step__edit"') == 4
    assert '<a class="co-step__edit" href="?edit=address#step-address" data-co-edit>Edit' in html
    # A done step's one-line summary.
    assert "12/406, Sree Nilayam, Kaloor Kadavanthra Road, Kochi 682017, Kerala" in html


@pytest.mark.django_db
def test_contact_step_phone_rules(shopper):
    html = html_of(post(shopper, "contact", {"phone": "12345"}))
    assert PHONE_ERROR in html and 'id="step-contact" aria-current="step"' in html
    assert '<div class="form-errors" role="alert" tabindex="-1" data-form-errors>' in html
    assert EMAIL in html  # the account's email, fixed
    post(shopper, "contact", {"phone": "+91 98765-43210"})
    assert co.data(shopper.session)["contact"] == {"phone": "+919876543210"}


@pytest.mark.django_db
@pytest.mark.parametrize(
    "change, field, message",
    [
        ({"pincode": "012345"}, "pincode", PIN_ERROR),
        ({"pincode": "68201"}, "pincode", PIN_ERROR),
        ({"pincode": "68201A"}, "pincode", PIN_ERROR),
        ({"state_code": ""}, "state_code", STATE_ERROR),
        ({"state_code": "25"}, "state_code", STATE_ERROR),  # retired code
        ({"state_code": "99"}, "state_code", STATE_ERROR),
        ({"phone": "5876543210"}, "phone", PHONE_ERROR),
        ({"name": ""}, "name", "Enter the full name."),
        ({"line1": ""}, "line1", "Enter the house or building."),
        ({"line2": ""}, "line2", "Enter the street or area."),
        ({"city": ""}, "city", "Enter the city or town."),
    ],
)
def test_address_rules(change, field, message):
    form = AddressForm(data={**KERALA, **change})
    assert not form.is_valid()
    assert form.errors[field] == [message]


def test_address_form_cleans_and_landmark_is_optional():
    form = AddressForm(data={**KERALA, "pincode": "682 017", "phone": "098765-43210"})
    assert form.is_valid(), form.errors
    assert form.cleaned_data["pincode"] == "682017"
    assert form.cleaned_data["phone"] == "+919876543210"
    assert form.cleaned_data["landmark"] == ""
    assert list(form.fields) == [
        "name",
        "phone",
        "pincode",
        "line1",
        "line2",
        "landmark",
        "city",
        "state_code",
    ]  # accounts.Address's fields (DATA_MODEL section 3), so S3 can reuse the form
    choices = dict(form.fields["state_code"].choices)
    assert choices[""] == "Choose a state" and choices["32"] == "Kerala"
    assert "25" not in choices and "28" not in choices


@pytest.mark.django_db
def test_address_step_errors_on_the_page(shopper):
    post(shopper, "contact", {"phone": "98765 43210"})
    html = html_of(post(shopper, "address", {**KERALA, "pincode": "012345", "state_code": ""}))
    assert f'<li><a href="#id_pincode">{text(PIN_ERROR)}</a></li>' in html
    assert f'<li><a href="#id_state_code">{STATE_ERROR}</a></li>' in html
    assert 'id="step-address" aria-current="step"' in html
    assert "address" not in co.data(shopper.session)


# ---------- GSTIN ----------


def valid_gstin(first_14):
    return first_14 + gstin_check_character(first_14)


@pytest.mark.parametrize(
    "gstin, message",
    [
        ("32ABCDE1234F1Z", "Enter a 15-character GSTIN in capitals, such as 32ABCDE1234F1Z5."),
        ("32ABCDE1234F1X5", "Enter a 15-character GSTIN in capitals, such as 32ABCDE1234F1Z5."),
        (
            "27AAPFU0939F1ZW",
            "This GSTIN's last character doesn't match. Check it for a typing mistake.",
        ),
        (valid_gstin("99AAPFU0939F1Z"), GSTIN_STATE_ERROR),
        (valid_gstin("25AAPFU0939F1Z"), GSTIN_STATE_ERROR),  # retired code
    ],
)
def test_gstin_format_and_check_character(gstin, message):
    form = BillingForm(data={"same_as_delivery": "on", "gstin": gstin, "company_name": "Acme"})
    assert not form.is_valid()
    assert form.errors["gstin"] == [message]


def test_a_valid_gstin_any_case_and_spaces():
    form = BillingForm(
        data={"same_as_delivery": "on", "gstin": " 27aapfu 0939f1zv ", "company_name": "Acme"}
    )
    assert form.is_valid(), form.errors
    assert form.cleaned_data["gstin"] == "27AAPFU0939F1ZV"


def test_gstin_and_business_name_go_together():
    form = BillingForm(data={"same_as_delivery": "on", "gstin": "27AAPFU0939F1ZV"})
    assert form.errors["company_name"] == ["Enter the business name for the invoice."]
    form = BillingForm(data={"same_as_delivery": "on", "company_name": "Acme"})
    assert form.errors["gstin"] == ["Enter the GSTIN, or leave the business name empty."]
    assert BillingForm(data={"same_as_delivery": "on"}).is_valid()


@pytest.mark.django_db
def test_billing_step(shopper):
    post(shopper, "contact", {"phone": "98765 43210"})
    post(shopper, "address", KERALA)
    post(shopper, "delivery")
    html = html_of(shopper.get("/checkout/"))
    assert (
        '<input type="checkbox" name="same_as_delivery" id="id_same_as_delivery" checked>' in html
    )
    assert '<summary class="co-gstin__toggle">' in html
    assert "Add GSTIN for a business invoice</summary>" in html
    assert '<details class="co-gstin">' in html  # closed until used
    # Unticked: the billing address is checked too.
    html = html_of(post(shopper, "billing", {"billing-pincode": "0"}))
    assert '<li><a href="#id_billing-pincode">' in html and "billing" not in co.data(
        shopper.session
    )
    # A wrong check character opens the GSTIN box with its error.
    html = html_of(post(shopper, "billing", {"same_as_delivery": "on", "gstin": "27AAPFU0939F1ZW"}))
    assert '<details class="co-gstin" open>' in html
    billing_address = {f"billing-{k}": v for k, v in KARNATAKA.items()}
    post(
        shopper, "billing", {**billing_address, "gstin": "27AAPFU0939F1ZV", "company_name": "Acme"}
    )
    saved = co.data(shopper.session)["billing"]
    assert saved["same"] is False and saved["address"]["state_code"] == "29"
    assert saved["gstin"] == "27AAPFU0939F1ZV" and saved["company_name"] == "Acme"
    # The billing address never changes the place of supply (CHK-05: the delivery state).
    assert co.current(shopper.session).numbers["state"] == "32"


# ---------- Delivery ----------


@pytest.mark.django_db
def test_delivery_quote_in_sample_mode(client):
    client.get("/cart/")
    lines = lines_of(client)
    quote = delivery_quote(lines, {"state_code": "29"})
    assert quote.served and quote.charge == SAMPLE_CHARGE == Decimal("1500") and quote.sample
    for state in ("31", "35"):  # Lakshadweep, Andaman and Nicobar: sample "not served"
        refused = delivery_quote(lines, {"state_code": state})
        assert not refused.served and refused.charge == 0 and refused.message == NOT_SERVED
    with pytest.raises(ValueError):
        delivery_quote(lines, {"state_code": "25"})
    made = [sample._line("l-shaped-fabric-sofa-beige", "STD", 1)]
    assert delivery_quote(made, {"state_code": "32"}).made_to_order is True


def test_delivery_quote_outside_sample_mode(settings):
    settings.SHOW_SAMPLE_CONTENT = True
    lines = [sample._line("l-shaped-fabric-sofa-beige", "STD", 1)]
    settings.SHOW_SAMPLE_CONTENT = False
    with pytest.raises(DeliveryNotSetUp, match="Delivery charges are not set up yet."):
        delivery_quote(lines, {"state_code": "32"})


@pytest.mark.django_db
def test_checkout_when_delivery_is_not_set_up(shopper):
    post(shopper, "contact", {"phone": "98765 43210"})
    post(shopper, "address", KERALA)
    with mock.patch(
        "orders.checkout.delivery_quote",
        side_effect=DeliveryNotSetUp("Delivery charges are not set up yet."),
    ):
        html = html_of(shopper.get("/checkout/"))
        assert (
            "Delivery charges are not set up yet.</strong> Please contact us to complete this "
            "order." in html
        )
        assert 'id="co-form-delivery"' not in html  # no way on
        assert "<dd>Please contact us</dd>" in html
        response = post(shopper, "delivery")
        assert (
            response.status_code == 200
            and "Please contact us to complete this order." in html_of(response)
        )
        assert "delivery" not in co.data(shopper.session)


@pytest.mark.django_db
def test_delivery_step(shopper):
    post(shopper, "contact", {"phone": "98765 43210"})
    post(shopper, "address", KERALA)
    html = html_of(shopper.get("/checkout/"))
    assert "Home delivery to Kochi 682017, Kerala</span>" in html
    assert 'co-option__price">₹1,500 <span class="co-sample">Sample</span></span>' in html
    assert "Delivered to your address." in html
    assert "A sample charge, for review." in html
    # No promised dates, no "free delivery", no courier names.
    for claim in ("Free delivery", "free delivery", "Delivered by", "days", "Sample Courier"):
        assert claim not in html, claim


@pytest.mark.django_db
def test_made_to_order_items_get_no_date(shopper):
    shopper.post("/cart/add/", {"variant": "SOF-0007-STD", "quantity": "1"})
    post(shopper, "contact", {"phone": "98765 43210"})
    post(shopper, "address", KERALA)
    html = html_of(shopper.get("/checkout/"))
    assert text(MADE_TO_ORDER) in html


@pytest.mark.django_db
def test_a_state_not_served_stops_at_delivery(shopper):
    post(shopper, "contact", {"phone": "98765 43210"})
    post(shopper, "address", {**KERALA, "state_code": "31"})
    html = html_of(shopper.get("/checkout/"))
    assert f"<strong>{text(NOT_SERVED)}</strong>" in html
    assert 'href="?edit=address#step-address" data-co-edit>Change the delivery address</a>' in html
    assert 'id="co-form-delivery"' not in html and 'form="co-form-delivery"' not in html
    post(shopper, "delivery")
    assert "delivery" not in co.data(shopper.session)


def test_delivery_tax_line_with_one_rate():
    """PLACEHOLDER UNTIL THE CA CONFIRMS: the highest rate among the lines, its HSN code."""
    lines = [
        {
            "unit_price": Decimal("1000"),
            "quantity": 1,
            "hsn_code": "9403",
            "code_type": "hsn",
            "gst_rate": Decimal("18"),
            "price_includes_tax": True,
        },
        {
            "unit_price": Decimal("500"),
            "quantity": 2,
            "hsn_code": "9401",
            "code_type": "hsn",
            "gst_rate": Decimal("18"),
            "price_includes_tax": True,
        },
    ]
    line = delivery_tax_line(Decimal("1500"), lines)
    assert line == {
        "unit_price": Decimal("1500"),
        "quantity": 1,
        "hsn_code": "9403",
        "code_type": "hsn",
        "gst_rate": Decimal("18"),
        "price_includes_tax": True,
    }  # equal rates: the first line's code
    result = calculate_gst([*lines, line], "32")
    assert result.lines[-1].line_total == Decimal("1500.00")
    assert result.lines[-1].cgst == result.lines[-1].sgst == Decimal("114.41")


def test_delivery_tax_line_with_mixed_rates():
    lines = [
        {
            "unit_price": Decimal("1000"),
            "quantity": 1,
            "hsn_code": "9403",
            "code_type": "hsn",
            "gst_rate": Decimal("12"),
            "price_includes_tax": True,
        },
        {
            "unit_price": Decimal("800"),
            "quantity": 1,
            "hsn_code": "9405",
            "code_type": "hsn",
            "gst_rate": Decimal("28"),
            "price_includes_tax": True,
        },
        {
            "unit_price": Decimal("400"),
            "quantity": 1,
            "hsn_code": "6302",
            "code_type": "hsn",
            "gst_rate": Decimal("5"),
            "price_includes_tax": True,
        },
    ]
    line = delivery_tax_line(1500, lines)
    assert line["gst_rate"] == Decimal("28") and line["hsn_code"] == "9405"
    result = calculate_gst([*lines, line], "29")
    assert result.lines[-1].igst == Decimal("328.13")  # 1500 - 1500 / 1.28
    assert delivery_tax_line(0, lines) is None
    with pytest.raises(ValueError):
        delivery_tax_line(1500, [])


def test_delivery_gst_is_one_function_and_documented():
    source = (BASE_DIR / "orders" / "delivery.py").read_text(encoding="utf-8")
    assert "PLACEHOLDER UNTIL THE CLIENT'S CA CONFIRMS" in source
    data_model = (BASE_DIR / "docs" / "DATA_MODEL.md").read_text(encoding="utf-8")
    assert "### Delivery GST (placeholder)" in data_model
    assert "placeholder until the client's CA confirms" in data_model
    # Only orders/checkout.py calls them; everything else gets its numbers from there.
    callers = {
        str(path.relative_to(BASE_DIR)).replace("\\", "/")
        for path in BASE_DIR.glob("*/*.py")
        if "tests" not in path.parts
        and (
            "delivery_tax_line(" in path.read_text(encoding="utf-8")
            or "delivery_quote(" in path.read_text(encoding="utf-8")
        )
    }
    assert callers == {"orders/checkout.py", "orders/delivery.py"}


# ---------- GST by place of supply ----------


def expected(lines, code, state):
    """The summary worked out by hand from the same building blocks."""
    tax_lines = [session_cart.tax_line(line) for line in lines]
    plain = calculate_gst(tax_lines, state)
    products = tax_lines
    discount = Decimal(0)
    if code:
        check = coupons.check(code, plain.total)
        discount = check.discount
        amounts = [int(line.line_total * 100) for line in plain.lines]
        shares = coupons.allocate(int(discount * 100), amounts)
        products = [
            dict(line, unit_price=Decimal(a - s) / 100, quantity=1)
            for line, a, s in zip(tax_lines, amounts, shares, strict=True)
        ]
    return calculate_gst([*products, delivery_tax_line(SAMPLE_CHARGE, tax_lines)], state), discount


@pytest.mark.django_db
@pytest.mark.parametrize("code", ["", "SAMPLE10"])
@pytest.mark.parametrize("address", [KERALA, KARNATAKA], ids=["kerala", "karnataka"])
def test_gst_follows_the_delivery_state(shopper, code, address):
    if code:
        shopper.post("/cart/", {"action": "coupon", "code": code})
    post(shopper, "contact", {"phone": "98765 43210"})
    post(shopper, "address", address)
    state = co.current(shopper.session)
    numbers = state.numbers
    result, discount = expected(state.lines, code, address["state_code"])
    assert numbers["state"] == address["state_code"]
    assert numbers["total"] == result.total
    assert numbers["cgst"] == result.cgst_total and numbers["sgst"] == result.sgst_total
    assert numbers["igst"] == result.igst_total
    assert numbers["discount"] == discount and numbers["delivery"] == SAMPLE_CHARGE
    assert numbers["total"] == numbers["subtotal"] - discount + SAMPLE_CHARGE
    html = html_of(shopper.get("/checkout/"))
    if address is KERALA:
        assert numbers["igst"] == 0 and numbers["cgst"] == numbers["sgst"] > 0
        assert "<dt>CGST</dt>" in html and "<dt>SGST</dt>" in html and "<dt>IGST</dt>" not in html
        assert "(place of supply: Kerala)" in html
    else:
        assert numbers["cgst"] == numbers["sgst"] == 0 and numbers["igst"] > 0
        assert "<dt>IGST</dt>" in html and "<dt>CGST</dt>" not in html
        assert "(place of supply: Karnataka)" in html
    if code:
        assert f'<dt>Coupon <span class="co-tag code">{code}</span></dt>' in html


@pytest.mark.django_db
def test_summary_before_the_address(shopper):
    html = html_of(shopper.get("/checkout/"))
    assert "<dt>Delivery</dt><dd>After your address</dd>" in html
    assert "Worked out again for your delivery state." in html
    assert "<dt>CGST</dt>" in html  # the seller's state, as in the cart


@pytest.mark.django_db
def test_changing_the_cart_or_the_address_confirms_delivery_again(shopper):
    to_review(shopper)
    assert co.current(shopper.session).open == "review"
    shopper.post("/cart/add/", {"variant": "SOF-0007-STD", "quantity": "1"})
    assert co.current(shopper.session).open == "delivery"
    post(shopper, "delivery")
    assert co.current(shopper.session).open == "review"
    post(shopper, "address", KARNATAKA)
    assert co.current(shopper.session).open == "delivery"


@pytest.mark.django_db
def test_edit_opens_a_done_step_only(shopper):
    to_review(shopper)
    html = html_of(shopper.get("/checkout/?edit=address"))
    assert 'id="step-address" aria-current="step"' in html
    assert 'value="682017"' in html and 'value="98765 43210"' in html
    # A step not reachable (delivery is to confirm again after a cart change) is not opened.
    shopper.post("/cart/add/", {"variant": "SOF-0007-STD", "quantity": "1"})
    assert co.current(shopper.session, edit="billing").open == "delivery"


# ---------- With JavaScript ----------


@pytest.mark.django_db
def test_steps_in_the_background(shopper):
    answer = post(shopper, "contact", {"phone": "98765 43210"}, HTTP_ACCEPT="application/json")
    data = answer.json()
    assert data["ok"] is True and data["open"] == "address"
    assert 'id="step-address" aria-current="step"' in data["steps"]
    assert '<dl class="co-rows__list">' in data["summary"]
    assert "<span data-co-mini-label>Order summary</span>" in data["mini"]
    assert 'style="--p: 0.25"' in data["line"] and "Step 2 of 5" in data["line"]
    assert 'form="co-form-address"' in data["bar"]
    bad = post(
        shopper, "address", {**KERALA, "pincode": "0"}, HTTP_ACCEPT="application/json"
    ).json()
    assert bad["ok"] is False and bad["open"] == "address" and text(PIN_ERROR) in bad["steps"]
    post(shopper, "address", KARNATAKA, HTTP_ACCEPT="application/json")
    edit = shopper.get("/checkout/?edit=contact", HTTP_ACCEPT="application/json").json()
    assert edit["open"] == "contact" and "<dt>IGST</dt>" in edit["summary"]


@pytest.mark.django_db
def test_review_in_the_background_goes_to_payment(shopper):
    to_review(shopper)
    answer = post(shopper, "review", {"agree": "on"}, HTTP_ACCEPT="application/json")
    assert answer.json() == {"ok": True, "redirect": "/checkout/pay/"}


def test_checkout_script():
    script = js()
    assert 'headers: { Accept: "application/json" },' in script
    assert "body: new FormData(form)," in script  # with the form's CSRF token
    assert 'document.querySelectorAll("[data-co-summary]").forEach(' in script
    assert (
        'var target = errors || steps.querySelector("#step-" + answer.open + "-title");' in script
    )
    assert "form.submit();" in script  # anything wrong: sent normally
    assert "window.location.assign(link.href);" in script
    assert "fields.hidden = box.checked;" in script
    assert "if (answer.redirect) {" in script


# ---------- Review and pay ----------


@pytest.mark.django_db
def test_the_terms_box_is_required_and_never_ticked(shopper):
    to_review(shopper)
    html = html_of(shopper.get("/checkout/"))
    box = re.search(r'<input type="checkbox" name="agree"[^>]*>', html)[0]
    assert "checked" not in box and "required" in box
    assert 'href="/terms/"' in html and 'href="/refund-policy/"' in html
    assert 'href="/shipping-policy/"' in html
    assert re.search(
        r'<button class="btn btn--primary btn--block co-button-big co-pay" type="submit">'
        r"Pay ₹[\d,]+ <span",
        html,
    )
    html = html_of(post(shopper, "review", {}))
    assert TERMS_ERROR in html and "agreed" not in co.data(shopper.session)
    assert shopper.get("/checkout/pay/")["Location"] == "/checkout/#step-review"


@pytest.mark.django_db
def test_review_shows_the_whole_order(shopper):
    to_review(
        shopper,
        billing={"same_as_delivery": "on", "gstin": "27AAPFU0939F1ZV", "company_name": "Acme"},
    )
    html = html_of(shopper.get("/checkout/"))
    review = html.split('id="step-review"')[1]
    for part in (
        "Deliver to",
        "Bill to",
        "Same as delivery address",
        'GSTIN <span class="code">27AAPFU0939F1ZV</span>, Acme',
        EMAIL,
        "98765 43210",
        'Home delivery · ₹1,500 <span class="co-sample">Sample</span>',
    ):
        assert part in review.split("</ol>")[0], part
    assert "Total including GST" in html  # the items and prices are in the summary panel


@pytest.mark.django_db
def test_pay_is_disabled_when_online_payment_is_not_set_up(shopper):
    to_review(shopper)
    with mock.patch("orders.views.sample.enabled", return_value=False):
        html = html_of(shopper.get("/checkout/"))
        assert re.search(
            r'<button class="btn btn--primary btn--block co-button-big co-pay" type="submit" '
            r"disabled "
            r'aria-describedby="co-pay-note">Pay ₹[\d,]+</button>',
            html,
        )
        assert f'<p class="co-secure" id="co-pay-note">{PAYMENT_NOT_READY}</p>' in html
        assert PAYMENT_NOT_READY in html_of(post(shopper, "review", {"agree": "on"}))
        assert shopper.get("/checkout/pay/")["Location"].startswith("/checkout/")


@pytest.mark.django_db
def test_sample_payment_page(shopper):
    to_review(shopper)
    post(shopper, "review", {"agree": "on"})
    html = html_of(shopper.get("/checkout/pay/"))
    assert "<strong>Sample payment.</strong> No money is taken." in html
    numbers = co.current(shopper.session).numbers
    total = inr(numbers["total"])
    assert f'type="submit" name="outcome" value="paid">Pay {total} (sample) <span' in html
    assert 'name="outcome" value="failed">Payment failed (sample)</button>' in html
    assert f'<p class="co-amount__total">{total}</p>' in html
    assert f"Including GST of {inr(numbers['gst_total'])}" in html
    # The four ways to pay, UPI chosen at first; no failed message yet.
    assert re.findall(r'name="method" value="(\w+)"', html) == list(sample.METHODS)
    assert 'value="upi" checked' in html and html.count(" checked") == 1
    assert 'id="failed"' not in html
    # The step line: all four steps done, on "Pay".
    assert 'style="--p: 1"' in html and html.count("co-line__step is-done") == 4
    assert "<strong>Pay</strong><span>Step 5 of 5</span>" in html
    assert 'href="/checkout/?edit=address#step-address">Change<' in html


@pytest.mark.django_db
def test_sample_payment_success(shopper):
    count = session_cart.count(shopper.session)
    assert count > 0
    response = pay(shopper)
    location = urlparse(response["Location"])
    assert re.fullmatch(r"/order/[0-9a-f-]{36}/", location.path)
    order_id = location.path.split("/")[2]
    # The number is never in the URL; the token is the UUID, signed.
    token = parse_qs(location.query)["t"][0]
    assert signing.loads(token, salt="orders.order-link") == order_id
    assert "SAMPLE" not in response["Location"]
    # The cart is emptied (CHK-09: once paid) and the checkout cleared.
    assert session_cart.count(shopper.session) == 0
    assert co.data(shopper.session) == {}
    order = sample.find(shopper.session, order_id)
    assert NUMBER.fullmatch(order["number"])
    assert order["number"].endswith("/00001") and order["status"] == "confirmed"
    assert order["email"] == EMAIL and order["phone"] == "+919876543210"
    assert len(mail.outbox) == 0  # sample: no email is sent
    # The next one counts on.
    shopper.get("/cart/")
    shopper.post("/cart/add/", {"variant": "SOF-0007-STD", "quantity": "1"})
    second = pay(shopper)["Location"]
    second_id = urlparse(second).path.split("/")[2]
    assert sample.find(shopper.session, second_id)["number"].endswith("/00002")


@pytest.mark.django_db
def test_sample_numbers_never_clash():
    from core.numbering import financial_year

    year = financial_year(sample.india_date(sample.timezone.now()))
    assert sample.next_number() == f"SAMPLE-ORD/{year}/00001"
    cache.set(f"orders:sample-number:{year}", 9000, timeout=None)
    assert sample.next_number() == f"SAMPLE-ORD/{year}/09004"  # 09001 to 09003 are fixed
    # Never core.models.NumberSequence: the real series is untouched.
    from core.models import NumberSequence

    assert not NumberSequence.objects.exists()


@pytest.mark.django_db
def test_sample_payment_failure(shopper):
    count = session_cart.count(shopper.session)
    response = pay(shopper, outcome="failed")
    # Back on the payment page, with the message and the terms still agreed.
    assert response["Location"] == "/checkout/pay/#failed"
    assert session_cart.count(shopper.session) == count  # the cart stays (PAY-08)
    assert sample.SESSION_KEY not in shopper.session  # no order
    message = f"<strong>{text(PAYMENT_FAILED)}</strong> {PAYMENT_FAILED_HELP}</p>"
    html = html_of(shopper.get("/checkout/pay/"))
    assert '<div class="co-alert co-alert--payment" id="failed" role="alert">' in html
    assert message in html
    # Going back to the review step shows it there too.
    html = html_of(shopper.get("/checkout/"))
    assert message in html and 'id="step-review" aria-current="step"' in html
    # Trying again from the payment page works, and clears the message with the checkout.
    paid = shopper.post("/checkout/pay/", {"outcome": "paid", "method": "upi"})
    assert paid["Location"].startswith("/order/") and co.data(shopper.session) == {}


@pytest.mark.django_db
def test_the_way_to_pay_is_kept_for_the_sample_order(shopper):
    pay(shopper, outcome="failed")
    shopper.post("/checkout/pay/", {"outcome": "failed", "method": "wallet"})
    assert 'value="wallet" checked' in html_of(shopper.get("/checkout/pay/"))
    location = shopper.post("/checkout/pay/", {"outcome": "paid", "method": "netbanking"})
    order = list(shopper.session[sample.SESSION_KEY].values())[0]
    assert order["method"] == "netbanking"
    assert "Paid by Netbanking (sample)" in html_of(shopper.get(location["Location"]))


@pytest.mark.django_db
def test_an_unknown_way_to_pay_is_dropped(shopper):
    to_review(shopper)
    post(shopper, "review", {"agree": "on"})
    data = {"outcome": "paid", "method": "<b>gold</b>"}
    html = html_of(shopper.get(shopper.post("/checkout/pay/", data)["Location"]))
    assert list(shopper.session[sample.SESSION_KEY].values())[0]["method"] == ""
    assert "gold" not in html and "Paid by" not in html


# ---------- The order page ----------


@pytest.mark.django_db
def test_confirmation(shopper):
    shopper.post("/cart/add/", {"variant": "SOF-0007-STD", "quantity": "1"})
    response = shopper.get(pay(shopper)["Location"])
    html = html_of(response)
    order = list(shopper.session[sample.SESSION_KEY].values())[0]
    assert 'id="order-title">Thank you, Asha. Your order is placed.</h1>' in html
    assert f'<strong class="co-number" id="order-number">{order["number"]}</strong>' in html
    assert 'data-copy="order-number"' in html
    assert f'We\'ve sent the details to <strong class="code">{EMAIL}</strong>.' in html
    assert "Sample: no email was sent" in html
    assert "What happens next" in html and text(MADE_TO_ORDER) in html
    # What happens next promises no times, calls or installation.
    steps = html.split('<ol class="co-next__steps">')[1].split("</ol>")[0]
    assert steps.count("<li") == 5 and "Delivered to your address." in steps
    for claim in ("working day", "days", "call", "install", "in your room", "our team"):
        assert claim not in steps.lower(), claim
    assert "Billing address" in html and "Same as delivery address" in html
    assert "+91 98•••••210" in html and "9876543210" not in html
    assert "<dt>CGST</dt>" in html and "(place of supply: Kerala)" in html
    assert re.search(
        r'<a class="btn btn--primary" href="/order/[0-9a-f-]{36}/\?t=[^"]+&amp;view=status">'
        r"Track your order <span",
        html,
    )
    assert '<a class="btn btn--secondary" href="/shop/">Continue shopping</a>' in html


@pytest.mark.django_db
def test_signed_links(client):
    order_id = FIXED_UUIDS["dispatched"]
    good = client.get(order_url(order_id))
    assert good.status_code == 200
    token = order_token(order_id)
    assert token_ok(order_id, token)
    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
    other = order_token(FIXED_UUIDS["delivered"])
    for t in (tampered, other, "", "x:y:z"):
        response = client.get(f"/order/{order_id}/?t={t}")
        assert response.status_code == 404, t
        assert "This order link has expired or isn't right" in html_of(response)
        assert 'href="/track/"' in html_of(response)
    assert client.get(f"/order/{order_id}/").status_code == 404
    unknown = str(uuid.uuid4())
    assert client.get(order_url(unknown)).status_code == 404


@pytest.mark.django_db
def test_links_expire_after_30_days(client):
    order_id = FIXED_UUIDS["dispatched"]
    with mock.patch("django.core.signing.time.time", return_value=time.time() - 31 * 86400):
        old = order_token(order_id)
    with mock.patch("django.core.signing.time.time", return_value=time.time() - 29 * 86400):
        recent = order_token(order_id)
    assert client.get(f"/order/{order_id}/?t={old}").status_code == 404
    assert client.get(f"/order/{order_id}/?t={recent}").status_code == 200


@pytest.mark.django_db
def test_an_order_from_another_browser_is_not_found(shopper):
    location = pay(shopper)["Location"]
    assert shopper.get(location).status_code == 200
    assert Client().get(location).status_code == 404  # sample orders live in the session


# ---------- Tracking ----------


@pytest.mark.django_db
@pytest.mark.parametrize(
    "number, contact",
    [
        ("SAMPLE-ORD/26-27/09002", "98123 45678"),
        ("sample-ord/26-27/09002", "+91 98123-45678"),
        (" SAMPLE - ORD / 26-27 / 09002 ", "098123 45678"),
        ("SAMPLE-ORD/26-27/09002", "Rahul@Example.com"),
    ],
)
def test_tracking_finds_an_order(client, number, contact):
    response = client.post("/track/", {"number": number, "contact": contact})
    assert response.status_code == 302
    location = response["Location"]
    assert location.startswith(f"/order/{FIXED_UUIDS['dispatched']}/?t=")
    assert location.endswith("&view=status")
    assert "98123" not in location and "SAMPLE" not in location


@pytest.mark.django_db
def test_wrong_details_get_the_same_message(client):
    wrong_number = client.post(
        "/track/", {"number": "SAMPLE-ORD/26-27/09009", "contact": "98123 45678"}
    )
    wrong_phone = client.post(
        "/track/", {"number": "SAMPLE-ORD/26-27/09002", "contact": "98123 45679"}
    )
    wrong_email = client.post(
        "/track/", {"number": "SAMPLE-ORD/26-27/09002", "contact": "asha@example.com"}
    )
    pages = [html_of(r) for r in (wrong_number, wrong_phone, wrong_email)]
    for html in pages:
        assert f'<h2 class="co-problem__title">{text(NOT_FOUND)}</h2>' in html
        assert NOT_FOUND_HELP in html
    strip = lambda h: re.sub(r'name="csrfmiddlewaretoken" value="[^"]+"|value="[^"]*"', "", h)  # noqa: E731
    assert strip(pages[0]) == strip(pages[1]) == strip(pages[2])


@pytest.mark.django_db
def test_tracking_is_rate_limited(client):
    for _ in range(5):
        client.post("/track/", {"number": "SAMPLE-ORD/26-27/09009", "contact": "98123 45678"})
    right = {"number": "SAMPLE-ORD/26-27/09002", "contact": "98123 45678"}
    response = client.post("/track/", right)
    assert response.status_code == 200 and TOO_MANY in html_of(response).replace("&#x27;", "'")
    # A browser-sent X-Forwarded-For does not change the address counted.
    assert client.post("/track/", right, HTTP_X_FORWARDED_FOR="203.0.113.9").status_code == 200
    # Another address is not blocked.
    assert client.post("/track/", right, REMOTE_ADDR="198.51.100.7").status_code == 302


@pytest.mark.django_db
def test_tracking_result(client):
    location = client.post(
        "/track/", {"number": "SAMPLE-ORD/26-27/09002", "contact": "9812345678"}
    )["Location"]
    html = html_of(client.get(location))
    assert 'Order <strong class="code">SAMPLE-ORD/26-27/09002</strong>' in html
    assert 'placed <time datetime="2026-12-05T10:00:00+05:30">5 December 2026</time>' in html
    assert "Status: </span>Dispatched</h2>" in html
    assert progress(html) == [
        ("done", "Order placed"),
        ("done", "Confirmed"),
        ("done", "Being prepared"),
        ("current", "Dispatched"),
        ("upcoming", "Delivered"),
    ]
    assert "--n: 5; --p: 0.75" in html
    assert "<dt>Courier</dt><dd>Sample Courier</dd>" in html
    assert '<span class="code" id="awb">SMPL1234567890</span>' in html and 'data-copy="awb"' in html
    assert '<li class="co-progress__step is-current" aria-current="step">' in html
    # The current step has no tick; it pulses.
    current = html.split('co-progress__step is-current"')[1].split("</li>")[0]
    assert "<svg" not in current
    # The form is there for another order, with the number but never the phone or email.
    assert 'action="/track/#result"' in html
    contact = re.search(r'<input[^>]*name="contact"[^>]*>', html)[0]
    assert "value=" not in contact
    assert "+91 98•••••678" in html and "9812345678" not in html
    assert (
        '<a class="btn btn--secondary" href="/contact/?order=SAMPLE-ORD%2F26-27%2F09002">Contact '
        "us</a>" in html
    )
    assert "Out for delivery" not in html
    assert "Bengaluru" in html and "Thank you" not in html


@pytest.mark.django_db
def test_in_production_and_delivered_samples(client):
    html = html_of(client.get(order_url(FIXED_UUIDS["in-production"], status=True)))
    assert "Status: </span>In production</h2>" in html
    assert "Your made-to-order items are being made." in html
    assert ("current", "In production") in progress(html) and "--p: 0.5" in html
    assert "here once it's dispatched." in html.replace("&#x27;", "'") and "<dt>Courier" not in html
    html = html_of(client.get(order_url(FIXED_UUIDS["delivered"], status=True)))
    assert "Status: </span>Delivered</h2>" in html
    # Delivered is the end: every step is ticked, and nothing pulses.
    assert [state for state, _ in progress(html)] == ["done"] * 5
    assert '<li class="co-progress__step is-done" aria-current="step">' in html


@pytest.mark.django_db
def test_orders_from_the_sample_checkout_can_be_tracked(shopper):
    pay(shopper)
    order = list(shopper.session[sample.SESSION_KEY].values())[0]
    response = shopper.post(
        "/track/", {"number": order["number"].lower(), "contact": EMAIL.upper()}
    )
    assert response.status_code == 302
    html = html_of(shopper.get(response["Location"]))
    assert "Status: </span>Confirmed</h2>" in html


def test_no_sample_orders_outside_sample_mode(settings):
    settings.SHOW_SAMPLE_CONTENT = False
    assert sample.fixed_orders() == []
    assert sample.lookup({}, "SAMPLE-ORD/26-27/09002", "9812345678") is None


def test_timeline_rules():
    order = {
        "placed_at": "2026-12-01T10:00:00+05:30",
        "status": "cancelled",
        "made_to_order": False,
        "events": [
            {"status": "confirmed", "at": "2026-12-01T10:00:00+05:30"},
            {"status": "cancelled", "at": "2026-12-02T10:00:00+05:30"},
        ],
    }
    line = status.timeline(order)
    assert line["cancelled"] is not None
    assert [s["key"] for s in line["steps"]] == ["placed", "confirmed"]
    assert all(s["state"] == "done" for s in line["steps"])
    assert line["share"] == "1"
    cancelled = status.headline(order)
    assert cancelled == {"say": "This order was cancelled on 2 December 2026.", "tag": "Cancelled"}
    order.update(
        status="processing", events=[{"status": "processing", "at": "2026-12-02T10:00:00+05:30"}]
    )
    labels = [s["label"] for s in status.timeline(order)["steps"]]
    assert labels[2] == "Being prepared" and "Out for delivery" not in labels
    order["made_to_order"] = True
    assert status.timeline(order)["steps"][2]["label"] == "In production"


def test_mask_phone():
    assert status.mask_phone("+919876543210") == "+91 98•••••210"
    assert status.mask_phone("+911234") == "••••"


# ---------- Links, layout, /ui/ and docs ----------


@pytest.mark.django_db
def test_track_links_in_the_footer_and_cart_help(client):
    html = html_of(client.get("/"))
    assert '<li><a href="/track/">Track your order</a></li>' in html
    cart = html_of(client.get("/cart/"))
    assert '<a class="cart-help__link" href="/track/">Track your order' in cart


@pytest.mark.django_db
def test_phone_bar_and_summary(shopper):
    html = html_of(shopper.get("/checkout/"))
    assert '<button class="co-mini" type="button" aria-expanded="false" ' in html
    assert 'aria-controls="co-summary"' in html and 'id="co-summary"' in html
    assert re.search(r'<span class="co-mini__total">₹[\d,]+</span>', html)
    assert (
        '<button class="btn btn--dark co-bar__button" type="submit" '
        'form="co-form-contact">Continue</button>' in html
    )
    assert 'class="checkout-body has-co-bar"' in html
    assert html.count("data-co-summary") == 1  # one summary, opened by the button on phones


def test_layout_rules():
    r = css()
    phone = r.split("@media (max-width: 56.25em)")[1]
    # The bar: fixed at the bottom on phones only, never over the end of the page.
    assert ".co-bar { display: none; }" in r.split("@media")[0]
    assert ".co-bar { position: fixed;" in phone
    assert ".has-co-bar { padding-bottom: 5rem; }" in phone
    # The summary: sticky under the fixed header, opened by its button on phones, and simply
    # shown there without JavaScript.
    assert ".co-sum { position: sticky; top: calc(var(--header-fixed-height) + 1.5rem); }" in r
    assert ".js .co-side:not(.is-shown) { grid-template-rows: 0fr; visibility: hidden;" in phone
    assert ".no-js .co-mini { display: none; }" in phone
    # Fields 58 px, links and tick boxes at least 44 px, nothing wider than the screen.
    assert "height: 3.625rem;" in r
    for rule in (".co-step__edit {", ".co-check {", ".co-gstin__toggle {"):
        assert "min-height: var(--tap-size);" in r.split(rule)[1].split("}")[0], rule
    assert "overflow-wrap: anywhere;" in css("orders").split(".co-number {")[1].split("}")[0]


def test_cards_open_and_close_at_once():
    r = css()
    assert ".co-step__body { display: grid; grid-template-rows: 0fr; }" in r
    assert ".co-step.is-open .co-step__body { grid-template-rows: 1fr; }" in r
    script = js()
    assert '.scrollIntoView({ block: "start" });' in script and "setTimeout" not in script
    # A closed card keeps no form, so no id is on the page twice.
    assert re.search(r'inner\.innerHTML = fresh\.classList\.contains\("is-open"\)', script)


def test_nothing_is_hidden_at_first_or_moves():
    """The four pages stand still (DESIGN.md section 13)."""
    for name in ("checkout", "orders"):
        assert not re.search(r"\banimation|\btransition|@keyframes|co-rise|clip-path", css(name)), (
            name
        )


def test_no_colours_outside_the_tokens():
    for name in ("checkout", "orders"):
        assert not re.search(r"#[0-9A-Fa-f]{3,6}\b", css(name)), name


@pytest.mark.django_db
def test_checkout_takes_state_names_from_state_name(shopper, monkeypatch):
    """The delivery line, the place of supply and the review's address all call it."""
    asked = []

    def fake(code):
        asked.append(code)
        return f"State {code}"

    to_review(shopper)
    for module in ("orders.views", "orders.forms"):
        monkeypatch.setattr(f"{module}.state_name", fake)
    html = html_of(shopper.get("/checkout/"))
    assert "(place of supply: State 32)" in html
    review = html.split('id="step-review"')[1].split("</ol>")[0]
    assert "State 32" in review and "Kerala" not in review
    assert set(asked) == {"32"}


@pytest.mark.django_db
def test_the_step_line_follows_the_servers_step(shopper):
    to_review(shopper)
    html = html_of(shopper.get("/checkout/?edit=address"))
    line = html.split('<ol class="co-line"')[1].split("</ol>")[0]
    assert re.findall(r"co-line__step is-(\w+)", line) == ["done", "now", "next", "next", "next"]
    assert line.count('aria-current="step"') == 1 and "--p: 0.25" in line


def test_copy_buttons_only_say_copied_when_it_worked():
    script = (BASE_DIR / "static" / "js" / "orders.js").read_text(encoding="utf-8")
    assert 'label.textContent = ok ? "Copied" : "Not copied";' in script
    assert ".no-js .co-copy { display: none; }" in css()


@pytest.mark.django_db
def test_ui_preview_has_checkout_and_orders(client, settings):
    settings.DEBUG = True
    html = html_of(client.get("/ui/"))
    assert '<h2 id="ui-checkout">Checkout</h2>' in html
    assert '<h2 id="ui-orders">Order confirmation and tracking</h2>' in html
    for number, phone in (
        ("09001", "98765 43210"),
        ("09002", "98123 45678"),
        ("09003", "99001 12233"),
    ):
        assert f">SAMPLE-ORD/26-27/{number}</a></td><td>{phone}</td>" in html
    assert "<strong>Sample payment.</strong> No money is taken." in html
    assert "css/orders.css" in html and "js/orders.js" in html
    assert "This order was cancelled on 21 November 2026." in html
    assert "Thank you, Asha. Your order is placed." in html
    assert text(NOT_FOUND) in html
    assert "css/checkout.css" in html


def test_docs():
    prd = (BASE_DIR / "docs" / "PRD.md").read_text(encoding="utf-8")
    for page in (
        "My account",
        "Profile",
        "Addresses",
        "Order detail and tracking",
    ):
        row = next(line for line in prd.splitlines() if f"| {page} |" in line)
        assert "not in scope for now (decision 22 Dec)" in row, page
    assert "| Order confirmation | `/order/<order-uuid>/?t=<signed token>` |" in prd
    assert "| Track your order | `/track/` |" in prd
    design = (BASE_DIR / "docs" / "DESIGN.md").read_text(encoding="utf-8")
    for heading in ("### 8.9 Checkout", "### 8.10 Order confirmation", "### 8.11 Track your order"):
        assert heading in design


# ---------- The timelines on phones (docs/DESIGN.md section 12) ----------


def test_timeline_times_are_in_india():
    """ "23 Dec 2026, 5:37 pm", whatever time zone the value is in."""
    utc = datetime(2026, 12, 23, 12, 7, tzinfo=UTC)
    page = Template("{% load ui %}{{ at|short_time }}|{{ none|short_time }}")
    assert page.render(Context({"at": utc, "none": None})) == "23 Dec 2026, 5:37 pm|"
    morning = datetime(2026, 12, 23, 18, 35, tzinfo=UTC)
    assert page.render(Context({"at": morning})) == "24 Dec 2026, 12:05 am|"


@pytest.mark.django_db
@pytest.mark.parametrize("key", ["dispatched", "delivered", "cancelled"])
def test_dates_just_after_midnight_in_india(client, monkeypatch, key):
    """Stored in UTC, 18:35 on 9 December is 12:05 am on 10 December in India."""
    late = "2026-12-09T18:35:00+00:00"
    order = {**sample.find(None, FIXED_UUIDS["dispatched"]), "status": key, "placed_at": late}
    order["events"] = [{"status": s, "at": late} for s in ("confirmed", "dispatched", key)]
    assert " on 10 December 2026." in status.headline(order)["say"]
    assert status.happened_at("dispatched", order).isoformat() == "2026-12-10T00:05:00+05:30"
    monkeypatch.setattr(sample, "find", lambda session, order_uuid, user=None: order)
    for page in (True, False):
        html = html_of(client.get(order_url(FIXED_UUIDS["dispatched"], status=page)))
        # The order page has no timeline for a cancelled order, only the dates.
        timed = page or key != "cancelled"
        assert ("10 Dec 2026, 12:05 am" if timed else "10 December 2026") in html
        assert "9 Dec 2026" not in html and "9 December 2026" not in html
        assert "2026-12-09" not in html


@pytest.mark.django_db
def test_timelines_show_the_date_and_time(client):
    html = html_of(client.get(order_url(FIXED_UUIDS["dispatched"], status=True)))
    line = html.split('<ol class="co-progress"')[1].split("</ol>")[0]
    assert ">5 Dec 2026, 10:00 am</time>" in line and ">9 Dec 2026, 11:00 am</time>" in line
    with mock.patch("orders.views._just_placed", return_value=True):
        placed = html_of(client.get(order_url(FIXED_UUIDS["dispatched"])))
    assert ">5 Dec 2026, 10:00 am</time>" in placed.split('class="co-next__steps"')[1]


def test_every_part_of_a_timeline_step_has_its_place():
    """The marker in a 44 px column over every row; everything else in the second column."""
    phone = css("orders").split("@media (max-width: 56.25em)")[1]
    step = phone.split(".co-progress__step { display: grid;")[1].split("}")[0]
    assert "grid-template-columns: 44px minmax(0, 1fr);" in step
    assert "grid-template-rows: repeat(5, auto) 1fr;" in step  # so 1 / -1 is every row
    rest = phone.split(".co-progress__step > * {")[1].split("}")[0]
    assert "grid-column: 2;" in rest and "min-width: 0;" in rest
    mark = phone.split(".co-progress__step > .co-progress__mark {")[1].split("}")[0]
    assert "grid-row: 1 / -1; grid-column: 1; width: 44px;" in mark
    for name in ("co-next", "co-progress"):
        assert f".{name}__step > *" in phone and f".{name}__step > .{name}__mark" in phone
