"""Log in, register, log out and password reset (PRD pages 15 to 17, ACC-01 to ACC-03 and
ACC-06; INTEGRATION.md C11; docs/DESIGN.md §8.8)."""

import logging
import re
from pathlib import Path
from urllib.parse import quote

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client, RequestFactory
from django.urls import reverse

from accounts import ratelimit
from accounts.forms import PHONE_ERROR, TOO_MANY, WRONG, normalise_phone
from accounts.redirects import safe_next

BASE_DIR = Path(settings.BASE_DIR)
User = get_user_model()
EMAIL = "asha@example.com"
PASSWORD = "teak-almirah-42"
PLANNER = "/planner/?room=kitchen&restore=draft"
ENCODED = quote(PLANNER, safe="")  # %2Fplanner%2F%3Froom%3Dkitchen%26restore%3Ddraft
PAGES = [
    "/accounts/login/",
    "/accounts/register/",
    "/accounts/password/reset/",
    "/accounts/password/reset/sent/",
    "/accounts/password/reset/done/",
    "/accounts/password/reset/MQ/set-password/",
]


@pytest.fixture
def user(db):
    return User.objects.create_user(EMAIL, PASSWORD, first_name="Asha Menon", phone="+919876543210")


def log_in(client, email=EMAIL, password=PASSWORD, next_=None, **extra):
    data = {"username": email, "password": password}
    if next_ is not None:
        data["next"] = next_
    return client.post("/accounts/login/", data, **extra)


def register(client, next_=None, **fields):
    extra = {k: fields.pop(k) for k in list(fields) if k.startswith("HTTP_")}
    data = {
        "full_name": "Ravi Kumar",
        "email": "ravi@example.com",
        "phone": "98765 43210",
        "password": PASSWORD,
    } | fields
    if next_ is not None:
        data["next"] = next_
    return client.post("/accounts/register/", data, **extra)


def logged_in(client):
    return "_auth_user_id" in client.session


def html_of(response):
    return response.content.decode()


def main(html):
    return html[html.index('<main id="main"') : html.index("</main>")]


# ---------- URLs and settings ----------


def test_urls():
    assert reverse("accounts:login") == "/accounts/login/"
    assert reverse("accounts:logout") == "/accounts/logout/"
    assert reverse("accounts:register") == "/accounts/register/"
    assert reverse("accounts:password_reset") == "/accounts/password/reset/"
    assert reverse("accounts:password_reset_done") == "/accounts/password/reset/sent/"
    assert reverse("accounts:password_reset_complete") == "/accounts/password/reset/done/"
    assert (
        reverse("accounts:password_reset_confirm", args=["MQ", "abc-123"])
        == "/accounts/password/reset/MQ/abc-123/"
    )
    assert settings.LOGIN_URL == "/accounts/login/"
    assert settings.LOGIN_REDIRECT_URL == "/" == settings.LOGOUT_REDIRECT_URL
    assert settings.PASSWORD_RESET_TIMEOUT == 24 * 60 * 60


# ---------- Every page ----------


@pytest.mark.django_db
@pytest.mark.parametrize("path", PAGES)
def test_every_page_renders_noindex_and_uncached(client, path):
    response = client.get(path)
    assert response.status_code == 200
    html = html_of(response)
    assert '<meta name="robots" content="noindex">' in html
    assert "no-store" in response["Cache-Control"]
    assert '<div class="account-panel">' in html
    assert "css/account.css" in html and "js/account.js" in html
    assert "account-panel__logo" not in html  # no logo on the full pages
    assert '<dialog class="auth-dialog"' not in html  # no pop-up on the account pages
    assert len(re.findall(r"<h1\b", html)) == 1


@pytest.mark.django_db
@pytest.mark.parametrize(
    "path, title",
    [
        ("/accounts/login/", "Log in"),
        ("/accounts/register/", "Create account"),
        ("/accounts/password/reset/", "Reset your password"),
        ("/accounts/password/reset/sent/", "Check your email"),
        ("/accounts/password/reset/done/", "Password changed"),
        ("/accounts/password/reset/MQ/set-password/", "This link has expired"),
    ],
)
def test_titles(client, path, title):
    html = html_of(client.get(path))
    assert f'<h1 class="auth-form__title" id="auth-title">{title}</h1>' in html
    assert f"<title>{title} | " in html


@pytest.mark.django_db
def test_forms_carry_csrf(client):
    for path in ("/accounts/login/", "/accounts/register/", "/accounts/password/reset/"):
        html = html_of(client.get(path))
        assert html.count('name="csrfmiddlewaretoken"') == 1, path
        assert 'method="post"' in html and "novalidate" in html


@pytest.mark.django_db
@pytest.mark.parametrize(
    "path, data",
    [
        ("/accounts/login/", {"username": EMAIL, "password": PASSWORD}),
        ("/accounts/register/", {"email": "x@example.com"}),
        ("/accounts/password/reset/", {"email": EMAIL}),
        ("/accounts/logout/", {}),
    ],
)
def test_csrf_is_required(path, data):
    assert Client(enforce_csrf_checks=True).post(path, data).status_code == 403


@pytest.mark.django_db
def test_header_log_in_goes_to_the_login_page(client, user):
    """A real link to the full page (without JavaScript it goes there); with JavaScript it
    opens the pop-up instead."""
    html = html_of(client.get("/"))
    assert (
        '<a class="site-header__account" href="/accounts/login/" aria-haspopup="dialog" '
        "data-auth-open>" in html
    )
    assert '<a href="/accounts/login/" aria-haspopup="dialog" data-auth-open><svg' in html
    client.force_login(user)
    html = html_of(client.get("/"))
    assert '<a class="site-header__account" href="/account/">' in html
    assert "data-auth-open" not in html


# ---------- Log in ----------


@pytest.mark.django_db
def test_login_page(client):
    html = main(html_of(client.get("/accounts/login/")))
    assert (
        '<input type="email" name="username" autocomplete="email" autofocus maxlength="254" '
        'placeholder=" " required id="id_username">' in html
    )
    assert (
        '<label class="float-field__label" for="id_username">Email'
        '<span aria-hidden="true">*</span></label>' in html
    )
    assert (
        '<label class="float-field__label" for="id_password">Password'
        '<span aria-hidden="true">*</span></label>' in html
    )
    assert 'type="password" name="password" autocomplete="current-password" placeholder=" "' in html
    assert (
        '<p class="auth-form__forgot"><a href="/accounts/password/reset/" data-auth-swap>'
        "Forgot password?</a></p>" in html
    )
    assert '<button class="btn btn--dark btn--block auth-form__submit" type="submit">Log in' in html
    assert (
        '<p class="auth-form__switch">Don\'t have an account? '
        '<a href="/accounts/register/" data-auth-swap>Create one</a></p>' in html
    )
    # The order: email, password, forgot, button, create one.
    order = ["id_username", "id_password", "Forgot password?", "auth-form__submit", "Create one"]
    assert [html.index(x) for x in order] == sorted(html.index(x) for x in order)
    assert "remember" not in html.lower()
    assert 'name="next"' not in html  # only with a next


@pytest.mark.django_db
def test_login_works_and_ignores_capitals(client, user):
    response = log_in(client, email="  Asha@Example.COM ")
    assert response.status_code == 302 and response["Location"] == "/"
    assert logged_in(client)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "email, password", [(EMAIL, "wrong-password"), ("nobody@example.com", PASSWORD)]
)
def test_wrong_email_and_wrong_password_get_the_same_message(client, user, email, password):
    response = log_in(client, email=email, password=password)
    assert response.status_code == 200 and not logged_in(client)
    html = main(html_of(response))
    assert html.count(WRONG) == 1
    summary = html[html.index('<div class="form-errors"') :]
    assert summary.startswith(
        '<div class="form-errors" role="alert" tabindex="-1" data-form-errors>'
    )
    assert "<span>There's a problem</span></h2>" in summary
    assert f"<li>{WRONG}</li>" in summary


@pytest.mark.django_db
def test_empty_login_shows_each_field_error_twice(client):
    html = main(html_of(client.post("/accounts/login/", {})))
    # In the summary, linked to the field, and next to the field.
    assert '<li><a href="#id_username">Enter your email.</a></li>' in html
    assert '<li><a href="#id_password">Enter your password.</a></li>' in html
    assert '<p class="field__error" id="id_username_error">' in html
    assert 'aria-invalid="true"' in html


@pytest.mark.django_db
def test_inactive_account(client, user):
    user.is_active = False
    user.save()
    log_in(client)
    assert not logged_in(client)


@pytest.mark.django_db
def test_logout(client, user):
    client.force_login(user)
    assert client.get("/accounts/logout/").status_code == 405  # POST only
    response = client.post("/accounts/logout/", follow=True)
    assert response.redirect_chain == [("/", 302)]
    assert not logged_in(client)
    assert "You have logged out." in html_of(response)


@pytest.mark.django_db
def test_my_account_needs_login_and_has_log_out(client, user):
    response = client.get("/account/")
    assert response.status_code == 302
    assert response["Location"] == "/accounts/login/?next=/account/"
    client.force_login(user)
    html = html_of(client.get("/account/"))
    assert '<form method="post" action="/accounts/logout/">' in html
    assert '<meta name="robots" content="noindex">' in html


@pytest.mark.django_db
def test_the_session_cart_survives_login(client, user):
    client.post("/cart/add/", {"variant": "SOF-0049-STD", "quantity": "2"})
    log_in(client)
    assert client.session["cart"]["items"] == [["SOF-0049-STD", 2]]


# ---------- Register ----------


@pytest.mark.django_db
def test_register_page(client):
    html = main(html_of(client.get("/accounts/register/")))
    for name, label in (
        ("full_name", "Full name"),
        ("email", "Email"),
        ("phone", "Mobile number"),
        ("password", "Password"),
    ):
        assert (
            f'<label class="float-field__label" for="id_{name}">{label}'
            '<span aria-hidden="true">*</span></label>' in html
        ), label
    assert "(optional)" not in html  # every field is required
    assert 'autocomplete="name"' in html and 'autocomplete="new-password"' in html
    assert 'inputmode="tel"' in html
    assert "A 10-digit mobile number, such as 98765 43210. We add +91 for you." in html
    # The password rules show before typing, under the box.
    assert (
        '<p class="field__help" id="id_password_helptext">At least 8 characters. Not only '
        "numbers, not a common password, and not too like your name or email.</p>" in html
    )
    assert 'aria-describedby="id_password_helptext"' in html
    assert (
        "By creating an account you agree to our "
        '<a href="/terms/">Terms</a> and <a href="/privacy-policy/">Privacy Policy</a>.' in html
    )
    assert 'type="checkbox"' not in html  # no marketing box, ticked or not
    assert (
        '<button class="btn btn--dark btn--block auth-form__submit" type="submit">'
        "Create account" in html
    )
    assert 'Already have an account? <a href="/accounts/login/" data-auth-swap>Log in</a>' in html
    assert html.count("data-password-toggle") == 1


@pytest.mark.django_db
def test_register_creates_the_user_and_logs_them_in(client):
    response = register(client, email="Ravi@Example.com", full_name="  Ravi   Kumar ")
    assert response.status_code == 302 and response["Location"] == "/"
    user = User.objects.get(email="ravi@example.com")
    assert (user.first_name, user.last_name) == ("Ravi Kumar", "")
    assert user.phone == "+919876543210"
    assert user.check_password(PASSWORD) and not user.is_staff
    assert user.email_verified_at is None
    assert int(client.session["_auth_user_id"]) == user.pk


@pytest.mark.django_db
def test_register_refuses_an_email_already_used_whatever_its_capitals(client, user):
    response = register(client, email="ASHA@example.com")
    assert response.status_code == 200 and not logged_in(client)
    assert "An account with this email already exists. Log in, or reset your password." in (
        html_of(response)
    )
    assert User.objects.count() == 1


@pytest.mark.parametrize(
    "written, stored",
    [
        ("9876543210", "+919876543210"),
        ("98765 43210", "+919876543210"),
        ("+91 98765-43210", "+919876543210"),
        ("+919876543210", "+919876543210"),
        ("919876543210", "+919876543210"),
        ("09876543210", "+919876543210"),
        ("6000000000", "+916000000000"),
        ("5876543210", None),  # Indian mobiles start 6 to 9
        ("987654321", None),
        ("98765432101", None),
        ("+1 415 555 0100", None),
        ("phone", None),
        ("", None),
    ],
)
def test_phone_numbers(written, stored):
    assert normalise_phone(written) == stored


@pytest.mark.django_db
def test_register_errors(client):
    response = register(client, full_name="", email="ravi@", phone="12345", password="12345678")
    html = main(html_of(response))
    assert not logged_in(client) and User.objects.count() == 0
    assert '<li><a href="#id_full_name">Enter your full name.</a></li>' in html
    assert "Enter an email address like name@example.com." in html
    assert PHONE_ERROR in html
    assert "This password is entirely numeric." in html  # Django's validators
    assert "This password is too common." in html


@pytest.mark.django_db
def test_register_checks_the_password_against_the_name_and_email(client):
    html = html_of(register(client, email="ravikumar@example.com", password="ravikumar"))
    assert "The password is too similar to the" in html
    assert html_of(register(client, password="short1")).count("This password is too short.") == 2


# ---------- next (INTEGRATION.md C11, ACC-02) ----------


@pytest.mark.django_db
def test_next_with_two_query_parameters_is_kept_exactly(client, user):
    response = log_in(client, next_=PLANNER)
    assert response["Location"] == PLANNER


@pytest.mark.django_db
def test_an_encoded_next_is_kept_through_the_page(client, user):
    html = html_of(client.get(f"/accounts/login/?next={ENCODED}"))
    assert '<input type="hidden" name="next" value="/planner/?room=kitchen&amp;restore=draft">' in (
        html
    )
    # The link to register carries it, encoded again.
    assert f'<a href="/accounts/register/?next={ENCODED}" data-auth-swap>Create one</a>' in html
    assert f'<a href="/accounts/password/reset/?next={ENCODED}" data-auth-swap>' in html
    # Sent from the form's hidden field: the decoded path, kept whole.
    assert log_in(client, next_=PLANNER)["Location"] == PLANNER


@pytest.mark.django_db
def test_next_in_the_login_address_alone_also_works(client, user):
    response = client.post(
        f"/accounts/login/?next={ENCODED}", {"username": EMAIL, "password": PASSWORD}
    )
    assert response["Location"] == PLANNER


@pytest.mark.django_db
@pytest.mark.parametrize(
    "bad",
    [
        "https://evil.example/",
        "http://evil.example/planner/?room=kitchen",
        "//evil.example",
        "//evil.example/planner/",
        "///evil.example",
        "/\\evil.example",
        "\\\\evil.example",
        "javascript:alert(1)",
        "JavaScript:alert(1)",
        " javascript:alert(1)",
        "mailto:asha@example.com",
        "ftp://testserver/",
    ],
)
def test_unsafe_next_falls_back_to_the_home_page(client, user, bad):
    assert log_in(client, next_=bad)["Location"] == "/"
    html = html_of(client.get("/accounts/register/", {"next": bad}))
    assert 'name="next"' not in html


@pytest.mark.django_db
def test_register_keeps_next_through_to_the_logged_in_redirect(client):
    html = html_of(client.get(f"/accounts/register/?next={ENCODED}"))
    assert '<input type="hidden" name="next" value="/planner/?room=kitchen&amp;restore=draft">' in (
        html
    )
    assert f'<a href="/accounts/login/?next={ENCODED}" data-auth-swap>Log in</a>' in html
    # Through a failed try (the form shows again with next), then the account.
    html = html_of(register(client, next_=PLANNER, phone="12"))
    assert 'name="next" value="/planner/?room=kitchen&amp;restore=draft"' in html
    response = register(client, next_=PLANNER)
    assert response["Location"] == PLANNER and logged_in(client)


@pytest.mark.django_db
def test_register_refuses_an_external_next(client):
    assert register(client, next_="//evil.example")["Location"] == "/"


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/accounts/login/", "/accounts/register/"])
def test_a_logged_in_visitor_goes_to_next_or_home(client, user, path):
    client.force_login(user)
    assert client.get(path)["Location"] == "/"
    assert client.get(f"{path}?next={ENCODED}")["Location"] == PLANNER
    assert client.get(f"{path}?next=//evil.example")["Location"] == "/"


def test_safe_next_rules():
    factory = RequestFactory()
    request = factory.get("/accounts/login/")
    assert safe_next(request, PLANNER) == PLANNER
    assert safe_next(request, "/shop/?page=2&sort=price") == "/shop/?page=2&sort=price"
    assert safe_next(request, "http://testserver/cart/") == "http://testserver/cart/"
    assert safe_next(request, "https://evil.example/") == ""
    assert safe_next(request, "") == ""
    secure = factory.get("/accounts/login/", secure=True)
    assert safe_next(secure, "http://testserver/cart/") == ""  # no step down from HTTPS


# ---------- Password reset ----------


@pytest.mark.django_db
def test_reset_page(client):
    html = main(html_of(client.get("/accounts/password/reset/")))
    assert "Enter the email you use to log in." in html
    assert 'type="email" name="email" autocomplete="email" autofocus' in html
    assert (
        '<label class="float-field__label" for="id_email">Email'
        '<span aria-hidden="true">*</span></label>' in html
    )
    assert ">Send link</button>" in html
    assert '<a href="/accounts/login/" data-auth-swap>Back to log in</a>' in html


@pytest.mark.django_db
def test_reset_shows_the_same_page_for_known_and_unknown_emails(client, user):
    known = client.post("/accounts/password/reset/", {"email": EMAIL}, follow=True)
    unknown = client.post("/accounts/password/reset/", {"email": "nobody@example.com"}, follow=True)
    assert (
        known.redirect_chain == unknown.redirect_chain == [("/accounts/password/reset/sent/", 302)]
    )
    assert main(html_of(known)) == main(html_of(unknown))
    message = "If an account exists for that email, we've sent a link"
    assert message in html_of(known)
    assert len(mail.outbox) == 1 and mail.outbox[0].to == [EMAIL]


@pytest.mark.django_db
def test_the_full_reset(client, user):
    client.post("/accounts/password/reset/", {"email": "ASHA@example.com"})
    email = mail.outbox[0]
    assert email.subject.startswith("Reset your ") and email.subject.endswith(" password")
    assert "It works once, for 24 hours" in email.body
    assert "If you didn't ask for this, you can ignore this email." in email.body
    link = re.search(r"http://testserver(/accounts/password/reset/\S+/\S+/)", email.body)[1]
    response = client.get(link, follow=True)
    html = html_of(response)
    assert '<h1 class="auth-form__title" id="auth-title">Set a new password</h1>' in html
    assert '>New password<span aria-hidden="true">*</span></label>' in html
    assert '>New password again<span aria-hidden="true">*</span></label>' in html
    assert html.count("data-password-toggle") == 2
    form_url = response.redirect_chain[-1][0]
    mismatch = client.post(form_url, {"new_password1": "oak-dresser-77", "new_password2": "x"})
    assert "The two passwords are not the same." in html_of(mismatch)
    done = client.post(
        form_url, {"new_password1": "oak-dresser-77", "new_password2": "oak-dresser-77"}
    )
    assert done["Location"] == "/accounts/password/reset/done/"
    assert '<a class="btn btn--dark btn--block auth-form__submit" href="/accounts/login/">' in (
        html_of(client.get("/accounts/password/reset/done/"))
    )
    log_in(client, password="oak-dresser-77")
    assert logged_in(client)
    # A used link no longer works.
    html = html_of(client.get(link, follow=True))
    assert "This link has expired" in html and "Send a new link" in html


@pytest.mark.django_db
def test_reset_needs_a_valid_email(client):
    html = html_of(client.post("/accounts/password/reset/", {"email": "nope"}))
    assert "Enter an email address like name@example.com." in html
    assert not mail.outbox


# ---------- Limits (ACC-06) ----------


@pytest.mark.django_db
def test_login_is_limited_per_email(client, user):
    for _ in range(5):
        assert WRONG in html_of(log_in(client, password="wrong"))
    # The sixth try is refused even with the right password, from any address.
    html = html_of(log_in(client))
    assert TOO_MANY in html and not logged_in(client)
    html = html_of(log_in(Client(REMOTE_ADDR="10.0.0.9")))
    assert TOO_MANY in html
    # Another email from the same address is not stopped by this limit.
    User.objects.create_user("ravi@example.com", PASSWORD)
    log_in(client, email="ravi@example.com")
    assert logged_in(client)


@pytest.mark.django_db
def test_login_is_limited_per_ip_address(client, user):
    for n in range(20):
        log_in(client, email=f"guess{n}@example.com", password="wrong")
    assert TOO_MANY in html_of(log_in(client))
    other = Client(REMOTE_ADDR="10.0.0.9")
    log_in(other)
    assert logged_in(other)


@pytest.mark.django_db
def test_a_good_login_clears_the_email_count(client, user):
    for _ in range(4):
        log_in(client, password="wrong")
    log_in(client)
    assert logged_in(client)
    client.post("/accounts/logout/")
    for _ in range(4):
        log_in(client, password="wrong")
    log_in(client)
    assert logged_in(client)


@pytest.mark.django_db
def test_register_is_limited_per_ip_address(client):
    for _ in range(10):
        register(client, email="taken@", phone="1")  # failed tries count too
    html = html_of(register(client))
    assert "Too many tries. Please wait an hour and try again." in html
    assert not User.objects.filter(email="ravi@example.com").exists()


@pytest.mark.django_db
def test_reset_is_limited_per_email_and_looks_the_same(client, user):
    for _ in range(3):
        client.post("/accounts/password/reset/", {"email": EMAIL})
    response = client.post("/accounts/password/reset/", {"email": EMAIL})
    assert response["Location"] == "/accounts/password/reset/sent/"
    assert len(mail.outbox) == 3


@pytest.mark.django_db
def test_reset_is_limited_per_ip_address(client, user):
    for n in range(10):
        client.post("/accounts/password/reset/", {"email": f"n{n}@example.com"})
    client.post("/accounts/password/reset/", {"email": EMAIL})
    assert not mail.outbox


@pytest.mark.django_db
def test_limits_let_people_through_when_the_cache_is_down(client, user, monkeypatch, caplog):
    class Down:
        def __getattr__(self, name):
            def fail(*args, **kwargs):
                raise ConnectionError("Redis is down")

            return fail

    monkeypatch.setattr(ratelimit, "cache", Down())
    with caplog.at_level(logging.WARNING, logger="accounts.ratelimit"):
        log_in(client, password="wrong")
        log_in(client)
    assert logged_in(client)
    assert "the cache is unavailable" in caplog.text
    assert EMAIL not in caplog.text and "127.0.0.1" not in caplog.text


def test_limit_keys_hold_no_email_or_address():
    key = ratelimit._key(ratelimit.LOGIN_EMAIL, EMAIL)
    assert EMAIL not in key and "asha" not in key
    assert key == ratelimit._key(ratelimit.LOGIN_EMAIL, " ASHA@example.com ")


def test_the_limits():
    assert (ratelimit.LOGIN_EMAIL.tries, ratelimit.LOGIN_EMAIL.seconds) == (5, 900)
    assert (ratelimit.LOGIN_IP.tries, ratelimit.LOGIN_IP.seconds) == (20, 900)
    assert (ratelimit.REGISTER_IP.tries, ratelimit.REGISTER_IP.seconds) == (10, 3600)
    assert (ratelimit.RESET_EMAIL.tries, ratelimit.RESET_EMAIL.seconds) == (3, 3600)
    assert (ratelimit.RESET_IP.tries, ratelimit.RESET_IP.seconds) == (10, 3600)


# ---------- The visitor's IP address ----------


def test_x_forwarded_for_never_changes_the_address(settings):
    factory = RequestFactory()
    spoofed = factory.get("/", REMOTE_ADDR="127.0.0.1", HTTP_X_FORWARDED_FOR="203.0.113.7")
    settings.TRUST_X_REAL_IP = False
    assert ratelimit.client_ip(spoofed) == "127.0.0.1"
    settings.TRUST_X_REAL_IP = True  # behind Nginx: X-Real-IP only
    assert ratelimit.client_ip(spoofed) == "unknown"
    behind = factory.get("/", HTTP_X_REAL_IP="198.51.100.4", HTTP_X_FORWARDED_FOR="203.0.113.7")
    assert ratelimit.client_ip(behind) == "198.51.100.4"


@pytest.mark.django_db
def test_a_browser_sent_x_forwarded_for_does_not_escape_the_limit(client, user):
    for n in range(20):
        log_in(
            client,
            email=f"guess{n}@example.com",
            password="wrong",
            HTTP_X_FORWARDED_FOR=f"203.0.113.{n}",
        )
    assert TOO_MANY in html_of(log_in(client, HTTP_X_FORWARDED_FOR="198.51.100.200"))


@pytest.mark.django_db
def test_locally_a_browser_sent_x_real_ip_is_ignored(client, user):
    for n in range(20):
        log_in(client, email=f"g{n}@example.com", password="wrong", HTTP_X_REAL_IP=f"203.0.113.{n}")
    assert TOO_MANY in html_of(log_in(client, HTTP_X_REAL_IP="198.51.100.200"))


def test_nginx_sets_x_real_ip_for_the_app():
    proxy = (BASE_DIR / "deploy" / "nginx" / "store-proxy.conf").read_text(encoding="utf-8")
    assert "proxy_set_header X-Real-IP $remote_addr;" in proxy
    assert "$http_x_real_ip" not in proxy and "$proxy_add_x_forwarded_for" not in proxy
    site = (BASE_DIR / "deploy" / "nginx" / "store-staging.conf").read_text(encoding="utf-8")
    assert site.count("proxy_pass") == 0  # every location to the app uses the snippet
    assert site.count("include /etc/nginx/snippets/store-proxy.conf;") >= 3
    deployment = (BASE_DIR / "docs" / "DEPLOYMENT.md").read_text(encoding="utf-8")
    assert "**only** from the `X-Real-IP`" in deployment
    assert "never from `X-Forwarded-For`" in deployment


# ---------- The look ----------


def css():
    text = (BASE_DIR / "static" / "css" / "account.css").read_text(encoding="utf-8")
    return re.sub(r"\s+", " ", re.sub(r"/\*.*?\*/", "", text, flags=re.S))


def test_layout_rules():
    r = css()
    # The pop-up: 500 px, 48 px inside, square, on --color-deep at 60%.
    dialog = r.split(".auth-dialog {")[1].split("}")[0]
    assert "width: 31.25rem;" in dialog and "border-radius: 0;" in dialog
    assert ".auth-dialog::backdrop { background: rgb(26 46 66 / 0.6); }" in r
    assert ".auth-dialog__panel { position: relative; padding: var(--space-7); }" in r
    close = r.split(".auth-dialog__close {")[1].split("}")[0]
    assert "width: var(--tap-size);" in close and "height: var(--tap-size);" in close
    assert "top: var(--space-2);" in close and "right: var(--space-2);" in close
    title = r.split(".auth-form__title {")[1].split("}")[0]
    assert "font-size: 1.875rem;" in title and "font-weight: 400;" in title  # 30 px, 400
    # The full pages: the same 500 px panel on the panel colour.
    assert ".account-body main { background: var(--color-panel); }" in r
    panel = r.split(".account-panel {")[1].split("}")[0]
    assert "max-width: 31.25rem;" in panel
    assert "padding: var(--space-6) var(--space-4);" in panel  # 16 px at the sides on phones
    assert ".auth-form__submit { min-height: 3.25rem; }" in r  # 52 px
    tokens = (BASE_DIR / "static" / "css" / "tokens.css").read_text(encoding="utf-8")
    assert "--color-deep: #1A2E42;" in tokens  # rgb(26 46 66)


def test_small_screens():
    r = css()
    # Below 600 px the pop-up fills the screen and its content scrolls.
    assert (
        "@media (max-width: 37.4375em) { .auth-dialog { width: 100%; max-width: none; "
        "height: 100%; max-height: none; margin: 0; }" in r
    )
    assert "overflow: auto;" in r.split(".auth-dialog {")[1].split("}")[0]
    assert 37.4375 * 16 == 599
    # Fields: 56 px, 16 px text (no zoom on phones), a 1 px line, ink on focus.
    box = r.split(".float-field__box input {")[1].split("}")[0]
    assert "height: 3.5rem;" in box and "font-size: 1rem;" in box
    assert "border: 1px solid var(--color-line);" in box
    assert ".float-field__box input:focus { border-color: var(--color-ink);" in r
    eye = r.split(".float-field__eye {")[1].split("}")[0]
    assert "width: var(--tap-size);" in eye and "height: var(--tap-size);" in eye
    for selector in (".auth-form__forgot a, .auth-form__switch a",):
        assert "min-height: var(--tap-size);" in r.split(selector + " {")[1].split("}")[0]
    for value in re.findall(r"(?<![-\w])(?:min-)?width: ([\d.]+)rem", r):
        assert float(value) <= 31.25, value


@pytest.mark.django_db
def test_eye_button(client):
    html = html_of(client.get("/accounts/login/"))
    assert (
        '<button class="float-field__eye" type="button" aria-controls="id_password" '
        'aria-pressed="false" aria-label="Show password" data-password-toggle>'
        '<span class="float-field__show"><svg' in html
    )
    assert '<span class="float-field__hide"><svg' in html
    icons = (BASE_DIR / "templates" / "includes" / "icon.html").read_text(encoding="utf-8")
    assert '{% elif name == "eye" %}' in icons and '{% elif name == "eye-off" %}' in icons
    script = (BASE_DIR / "static" / "js" / "account.js").read_text(encoding="utf-8")
    assert 'input.type = show ? "text" : "password";' in script
    assert 'toggle.setAttribute("aria-pressed", show ? "true" : "false");' in script
    assert 'toggle.setAttribute("aria-label", show ? "Hide password" : "Show password");' in script
    assert 'document.querySelector("main > .account-page [data-form-errors]")' in script
    r = css()
    assert (
        '.float-field__eye[aria-pressed="false"] .float-field__hide, '
        '.float-field__eye[aria-pressed="true"] .float-field__show { display: none; }' in r
    )
    assert ".no-js .float-field__eye { display: none; }" in r


@pytest.mark.django_db
def test_ids_are_unique(client):
    for path in ("/accounts/login/", "/accounts/register/"):
        ids = re.findall(r'\bid="([^"]+)"', html_of(client.post(path, {})))
        assert len(ids) == len(set(ids)), path


@pytest.mark.django_db
@pytest.mark.parametrize("path", PAGES)
def test_no_invented_claims(client, path):
    words = re.sub(r"<[^>]+>", " ", main(html_of(client.get(path)))).lower()
    for claim in ("free delivery", "offer", "reward", "points", "% off", "newsletter", "secure"):
        assert claim not in words, claim


# ---------- Docs and /ui/ ----------


def test_docs():
    integration = (BASE_DIR / "docs" / "INTEGRATION.md").read_text(encoding="utf-8")
    assert "### C11. Login next parameter" in integration
    assert "| C11 | Login next parameter |" in integration
    assert "| 2026-12-22 | C11 added at Akhil's request | Akhil, by message |" in integration
    prd = (BASE_DIR / "docs" / "PRD.md").read_text(encoding="utf-8")
    acc02 = prd[prd.index("- **ACC-02**") : prd.index("- **ACC-03**")]
    assert "url_has_allowed_host_and_scheme" in acc02 and "`//evil.example` refused" in acc02
    design = (BASE_DIR / "docs" / "DESIGN.md").read_text(encoding="utf-8")
    assert "### 8.8 Log in pop-up and account pages" in design


@pytest.mark.django_db
def test_ui_preview_has_the_account_pages(client, settings):
    settings.DEBUG = True
    html = html_of(client.get("/ui/"))
    section = html[html.index('<h2 id="ui-account">') :]
    section = section[: section.index("</section>")]
    assert section.count('<div class="auth-dialog ui-auth__dialog">') == 5
    for heading in ("Log in", "Create account", "Reset your password", "Check your email"):
        assert f">{heading}</h2>" in section, heading
    assert f"<li>{WRONG}</li>" in section
    assert PHONE_ERROR in section
    assert 'aria-controls="ui-new-new_password1"' in section
    assert html.count('href="/static/css/account.css"') == 1
    assert html.count('src="/static/js/account.js"') == 1
    ids = re.findall(r'\bid="([^"]+)"', html)
    assert len(ids) == len(set(ids))


# ---------- The log in pop-up ----------

DIALOG = {"HTTP_X_AUTH_DIALOG": "1"}
PARTS = [
    ("/accounts/login/", "Log in"),
    ("/accounts/register/", "Create account"),
    ("/accounts/password/reset/", "Reset your password"),
]


def js_source():
    return (BASE_DIR / "static" / "js" / "account.js").read_text(encoding="utf-8")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "path", ["/", "/shop/", "/cart/", "/product/three-seater-fabric-sofa-cream/"]
)
def test_dialog_markup_on_pages_for_logged_out_visitors(client, path):
    html = html_of(client.get(path))
    assert html.count('<dialog class="auth-dialog"') == 1
    assert (
        '<dialog class="auth-dialog" id="auth-dialog" aria-modal="true" '
        'aria-labelledby="auth-title" data-auth-dialog>' in html
    )
    # Labelled by its heading, which is there even before a form loads.
    assert '<h2 class="visually-hidden" id="auth-title">Log in</h2>' in html
    assert (
        '<button class="auth-dialog__close" type="button" aria-label="Close" data-auth-close>'
        in html
    )
    assert html.index("</footer>") < html.index('<dialog class="auth-dialog"')
    assert "css/account.css" in html and "js/account.js" in html


@pytest.mark.django_db
def test_no_dialog_once_logged_in(client, user):
    client.force_login(user)
    html = html_of(client.get("/"))
    assert "auth-dialog" not in html and "js/account.js" not in html


@pytest.mark.django_db
@pytest.mark.parametrize("path, title", PARTS)
def test_the_pop_up_gets_the_form_part_alone(client, path, title):
    response = client.get(path, **DIALOG)
    assert response.status_code == 200 and response["X-Auth-Part"] == "1"
    html = html_of(response)
    assert "<html" not in html and "<header" not in html and "<footer" not in html
    assert html.lstrip().startswith(
        f'<h2 class="auth-form__title" id="auth-title" tabindex="-1">{title}</h2>'
    )
    assert html.count('name="csrfmiddlewaretoken"') == 1
    assert 'id="auth_' in html and 'id="id_' not in html  # its own field ids
    assert "data-auth-form" in html


@pytest.mark.django_db
@pytest.mark.parametrize("path, title", PARTS)
@pytest.mark.parametrize("headers", [{}, DIALOG], ids=["page", "pop-up"])
def test_vary_and_no_store_on_pages_and_parts(client, user, path, title, headers):
    for response in (
        client.get(path, **headers),
        client.post(path, {}, **headers),  # the form again, with errors
    ):
        assert "X-Auth-Dialog" in response["Vary"], path
        assert "no-store" in response["Cache-Control"], path
    # And the answers after success, from the server's other paths.
    if path == "/accounts/login/":
        done = log_in(client, **headers)
    elif path == "/accounts/register/":
        done = register(client, **headers)
    else:
        done = client.post(path, {"email": EMAIL}, **headers)
    assert "X-Auth-Dialog" in done["Vary"] and "no-store" in done["Cache-Control"]


@pytest.mark.django_db
def test_sent_and_set_password_pages_send_the_same_headers(client):
    for path in PAGES[3:]:
        response = client.get(path)
        assert "X-Auth-Dialog" in response["Vary"] and "no-store" in response["Cache-Control"]


@pytest.mark.django_db
def test_pop_up_log_in_success_answers_json(client, user):
    response = log_in(client, next_="/shop/?page=2&sort=price", **DIALOG)
    assert response.status_code == 200
    assert response.json() == {"ok": True, "redirect": "/shop/?page=2&sort=price"}
    assert logged_in(client)


@pytest.mark.django_db
def test_pop_up_log_in_errors_come_back_in_the_part(client, user):
    response = log_in(client, password="wrong", **DIALOG)
    assert response["X-Auth-Part"] == "1"
    html = html_of(response)
    assert f"<li>{WRONG}</li>" in html and "<html" not in html
    assert '<div class="form-errors" role="alert" tabindex="-1" data-form-errors>' in html
    assert not logged_in(client)
    empty = html_of(client.post("/accounts/login/", {}, **DIALOG))
    assert '<li><a href="#auth_username">Enter your email.</a></li>' in empty
    assert '<p class="field__error" id="auth_username_error">' in empty


@pytest.mark.django_db
def test_pop_up_rate_limit(client, user):
    for _ in range(5):
        log_in(client, password="wrong", **DIALOG)
    response = log_in(client, **DIALOG)
    assert TOO_MANY in html_of(response) and response["X-Auth-Part"] == "1"
    assert not logged_in(client)


@pytest.mark.django_db
def test_pop_up_needs_csrf(user):
    strict = Client(enforce_csrf_checks=True)
    assert (
        strict.post(
            "/accounts/login/", {"username": EMAIL, "password": PASSWORD}, **DIALOG
        ).status_code
        == 403
    )
    # With the token from the part, as the script sends it, it works.
    html = html_of(strict.get("/accounts/login/", **DIALOG))
    token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', html)[1]
    response = strict.post(
        "/accounts/login/",
        {"username": EMAIL, "password": PASSWORD, "csrfmiddlewaretoken": token},
        **DIALOG,
    )
    assert response.json()["ok"] is True


@pytest.mark.django_db
def test_pop_up_register(client):
    response = register(client, next_=PLANNER, **DIALOG)
    assert response.json() == {"ok": True, "redirect": PLANNER}
    assert logged_in(client)
    html = html_of(register(Client(), phone="1", **DIALOG))
    assert PHONE_ERROR in html and "<html" not in html


@pytest.mark.django_db
def test_pop_up_reset_shows_check_your_email_in_the_pop_up(client, user):
    for email in (EMAIL, "nobody@example.com"):
        response = client.post("/accounts/password/reset/", {"email": email}, **DIALOG)
        assert response.status_code == 200 and response["X-Auth-Part"] == "1"
        html = html_of(response)
        assert (
            '<h2 class="auth-form__title" id="auth-title" tabindex="-1">Check your email</h2>'
            in html
        )
        assert "If an account exists for that email, we've sent a link" in html
    assert len(mail.outbox) == 1


@pytest.mark.django_db
def test_swapping_keeps_next(client):
    """In the pop-up next is this page's path and query; every swap link carries it."""
    here = quote("/shop/?page=2&sort=price", safe="")
    login = html_of(client.get(f"/accounts/login/?next={here}", **DIALOG))
    assert '<input type="hidden" name="next" value="/shop/?page=2&amp;sort=price">' in login
    assert f'<a href="/accounts/register/?next={here}" data-auth-swap>Create one</a>' in login
    assert (
        f'<a href="/accounts/password/reset/?next={here}" data-auth-swap>Forgot password?</a>'
        in login
    )
    register_part = html_of(client.get(f"/accounts/register/?next={here}", **DIALOG))
    assert (
        '<h2 class="auth-form__title" id="auth-title" tabindex="-1">Create account</h2>'
        in register_part
    )
    assert f'<a href="/accounts/login/?next={here}" data-auth-swap>Log in</a>' in register_part
    reset_part = html_of(client.get(f"/accounts/password/reset/?next={here}", **DIALOG))
    assert f'<a href="/accounts/login/?next={here}" data-auth-swap>Back to log in</a>' in reset_part


@pytest.mark.django_db
def test_pop_up_refuses_an_unsafe_next(client, user):
    html = html_of(client.get("/accounts/login/?next=//evil.example", **DIALOG))
    assert 'name="next"' not in html
    assert log_in(client, next_="https://evil.example/", **DIALOG).json()["redirect"] == "/"


@pytest.mark.django_db
def test_pop_up_when_already_logged_in(client, user):
    client.force_login(user)
    response = client.get(f"/accounts/login/?next={ENCODED}", **DIALOG)
    assert response.json() == {"ok": True, "redirect": PLANNER}
    assert client.get("/accounts/register/", **DIALOG).json() == {"ok": True, "redirect": "/"}


def test_pop_up_script():
    script = js_source()
    # Opening: the header link and the drawer tile; the form part from the server with next.
    assert 'document.querySelectorAll("[data-auth-open]").forEach(' in script
    assert 'var HEADERS = { "X-Auth-Dialog": "1" };' in script
    assert "return window.location.pathname + window.location.search;" in script
    assert 'if (!url.searchParams.has("next")) url.searchParams.set("next", here());' in script
    assert (
        'if (response.headers.get("X-Auth-Part") !== "1") throw new Error("not a form part");'
        in script
    )
    # Without the part (no server), the link is followed to the full page.
    assert "window.location.assign(link.href);" in script
    # Sending: in the background, with the form's CSRF token; success reloads this page.
    assert "body: new FormData(form)," in script and 'method: "POST",' in script
    assert "if (answer.redirect === here()) window.location.reload();" in script
    # Swapping: focus to the new heading; opening: focus to the first field.
    assert 'load(link.href, "heading")' in script and 'load(link.href, "field")' in script
    assert 'if (!target) target = body.querySelector("#auth-title");' in script
    # Closing: the backdrop, the button and Esc (the native dialog); focus goes back.
    assert "if (event.target === dialog) dialog.close();" in script
    assert 'dialog.querySelector("[data-auth-close]").addEventListener("click"' in script
    assert "if (opener && document.contains(opener)) opener.focus();" in script
    # The page behind does not scroll: the viewer's lock, shared.
    assert "window.QNCScrollLock.lock();" in script and "window.QNCScrollLock.unlock();" in script
    # From the drawer: it closes first, and focus later returns to the menu button.
    assert "if (drawer.open) drawer.close();" in script
    assert "dialog.showModal();" in script


def test_pop_up_title_has_its_tab_stop():
    for name in ("_login_form", "_register_form", "_reset_form", "_reset_sent"):
        part = (BASE_DIR / "templates" / "accounts" / f"{name}.html").read_text(encoding="utf-8")
        assert 'tabindex="-1"' in part and "{% if in_dialog %}<h2" in part, name


def test_floating_label_rules():
    r = css()
    assert (
        ".float-field__box input:focus + .float-field__label, "
        ".float-field__box input:not(:placeholder-shown) + .float-field__label { top: 0.875rem; "
        "font-size: 0.875rem; }" in r
    )
    assert ".float-field__box input:-webkit-autofill + .float-field__label" in r
    label = r.split(".float-field__label {")[1].split("}")[0]
    assert "pointer-events: none;" in label and "position: absolute;" in label
    # The label stays visible: never hidden, only moved and made smaller.
    assert "display: none" not in label and "opacity: 0" not in label


@pytest.mark.django_db
def test_drawer_tile_opens_the_pop_up(client):
    html = html_of(client.get("/"))
    tile = re.search(r'<li><a href="/accounts/login/"[^>]*>', html)[0]
    assert 'aria-haspopup="dialog" data-auth-open' in tile


@pytest.mark.django_db
def test_editor_page_has_no_pop_up(rf):
    from django.contrib.auth.models import AnonymousUser
    from django.template import RequestContext, Template

    request = rf.get("/")
    request.user = AnonymousUser()
    html = Template("{% extends 'base_fullscreen.html' %}").render(RequestContext(request))
    assert "<dialog" not in html
    assert '<a class="site-header__account" href="/accounts/login/">' in html
