"""The policy pages, the grievance section, their links, the closed checkout and launch_check
(docs/DESIGN.md sections 8.13 and 8.15)."""

import dataclasses
import datetime
import re
from io import StringIO

import pytest
from django.core.management import call_command

from core import policies
from core.models import SiteSettings
from core.tests.test_admin import change_url, owner_client, settings_form, superuser  # noqa: F401
from core.tests.test_ui import fill_settings, parse

URLS = {
    "privacy": "/privacy-policy/",
    "terms": "/terms/",
    "refund": "/refund-policy/",
    "shipping": "/shipping-policy/",
    "warranty": "/warranty/",
    "dark_patterns": "/dark-patterns-certificate/",
}
BOX = "[Text from QNC]"
OFFICER = {
    "legal_name": "Test <Legal> Name Private Limited",
    "office_address": "1 Head Office Road\nKochi 682001",
    "branches": "Branch One, Thrissur\nBranch Two, Kollam",
    "gstin": "32AAAAA0000A1ZB",
    "care_landline": "+91 484 111 1111",
    "care_mobile": "+91 98470 11111",
    "care_email": "care@example.com",
    "grievance_name": "Test Officer",
    "grievance_designation": "Manager",
    "grievance_landline": "+91 484 222 2222",
    "grievance_mobile": "+91 98470 22222",
    "grievance_email": "officer@example.com",
    "return_shipping": "Test return cost",
    "ways_to_pay": "Test ways to pay",
    "audit_date": datetime.date(2026, 12, 1),
    "audit_signed_by": "Test Signer",
}


@pytest.fixture(autouse=True)
def sample_mode(settings):
    settings.SHOW_SAMPLE_CONTENT = True


@pytest.fixture
def production(settings):
    settings.SHOW_SAMPLE_CONTENT = False


@pytest.fixture
def fill(django_capture_on_commit_callbacks):
    def save(**values):
        with django_capture_on_commit_callbacks(execute=True):
            fill_settings(**values)

    return save


def publish(monkeypatch, *keys):
    """These pages with approved text, as when QNC has sent it."""
    ready = [
        dataclasses.replace(
            policy,
            updated=datetime.date(2026, 12, 29),
            sections=tuple(
                dataclasses.replace(s, text="Approved <text>.\n\n- One\n- Two")
                for s in policy.sections
            ),
        )
        if policy.key in keys
        else policy
        for policy in policies.POLICIES
    ]
    monkeypatch.setattr(policies, "POLICIES", ready)
    monkeypatch.setattr(policies, "BY_KEY", {p.key: p for p in ready})


def get(client, path, status=200):
    response = client.get(path)
    assert response.status_code == status, path
    return response.content.decode()


def test_every_policy_has_its_url():
    assert {p.key: p.url for p in policies.POLICIES} == URLS


@pytest.mark.django_db
@pytest.mark.parametrize("key", URLS)
def test_page_with_boxes_in_sample_mode(client, key):
    html = get(client, URLS[key])
    policy = policies.BY_KEY[key]
    assert f'<h1 id="page-title">{policy.title}</h1>' in html
    assert '<meta name="robots" content="noindex">' in html and "Last updated:" not in html
    # Every section and the date have a box, and each says what is needed.
    assert html.count(BOX) == len(policy.sections) + 1
    assert ("data-policy-contents" in html) is (len(policy.sections) >= 4)
    page = parse(html)
    assert len(page.ids) == len(set(page.ids))
    assert {f"{s.key}" for s in policy.sections} <= set(page.ids)


def test_boxes_state_no_days_fees_or_periods():
    """Nothing invented: no number may stand in what a box asks for, or in ready text."""
    sections = [s for p in policies.POLICIES for s in p.sections] + [policies.COMPLAINT_STEPS]
    words = [s.needed for s in sections] + [p.intro for p in policies.POLICIES]
    for text in words:
        assert not re.search(r"\d|₹|%|free|guarantee|one month|48", text.replace("3D", "")), text
    assert not any(s.text for s in sections)
    assert not any(p.updated for p in policies.POLICIES)


@pytest.mark.django_db
@pytest.mark.parametrize("key", URLS)
def test_production_404_until_complete_then_published(client, fill, production, monkeypatch, key):
    get(client, URLS[key], 404)
    fill(**OFFICER)
    get(client, URLS[key], 404)  # settings alone are not enough
    publish(monkeypatch, key)
    html = get(client, URLS[key])
    assert "Last updated: 29 December 2026" in html
    assert BOX not in html and 'content="noindex"' not in html and "Sample picture" not in html
    assert "<p>Approved &lt;text&gt;.</p><ul><li>One</li><li>Two</li></ul>" in html


@pytest.mark.django_db
def test_partly_missing_is_still_closed(client, fill, production, monkeypatch):
    publish(monkeypatch, *URLS)
    fill(**(OFFICER | {"ways_to_pay": "", "return_shipping": "", "audit_signed_by": ""}))
    for key in ("terms", "refund", "dark_patterns"):
        get(client, URLS[key], 404)
    fill(**OFFICER)
    terms = get(client, "/terms/")
    assert "Test ways to pay" in terms and "Test &lt;Legal&gt; Name Private Limited" in terms
    assert "Test return cost" in get(client, "/refund-policy/")
    certificate = get(client, "/dark-patterns-certificate/")
    assert "1 December 2026" in certificate and "Test Signer" in certificate


@pytest.mark.django_db
def test_no_link_to_a_closed_policy(client, fill, production, monkeypatch):
    paths = ("/", "/cart/", "/contact/", "/accounts/register/", "/shop/")
    for path in paths:
        html = get(client, path)
        for url in URLS.values():
            assert url not in html, (path, url)
        assert "#grievance" not in html and "By creating an account" not in html
    publish(monkeypatch, "privacy")
    assert 'agree to our <a href="/privacy-policy/">Privacy Policy</a>.' in get(
        client, "/accounts/register/"
    )
    publish(monkeypatch, *URLS)
    fill(**OFFICER)
    for path in paths:
        html = get(client, path)
        for url in URLS.values():
            assert f'href="{url}"' in html, (path, url)
        assert 'href="/contact/#grievance"' in html


# ---------- Checkout ----------


def test_checkout_needs_the_three_policies(fill, production, monkeypatch, db):
    fill(**OFFICER)
    assert not policies.checkout_open()
    publish(monkeypatch, "terms", "refund")
    assert not policies.checkout_open()
    publish(monkeypatch, "terms", "refund", "shipping")
    assert policies.checkout_open()


@pytest.mark.django_db
def test_closed_checkout(client, monkeypatch):
    get(client, "/cart/")
    get(client, "/checkout/")
    monkeypatch.setattr(policies, "checkout_open", lambda site=None: False)
    monkeypatch.setattr("orders.views.checkout_open", lambda: False)
    cart = get(client, "/cart/")
    assert "Online orders are not open yet." in cart and 'href="/checkout/"' not in cart
    for path in ("/checkout/", "/checkout/pay/"):
        assert client.get(path)["Location"] == "/cart/"
        assert client.post(path, {"step": "contact"})["Location"] == "/cart/"
    answer = client.post("/checkout/", headers={"accept": "application/json"}).json()
    assert answer == {"ok": False, "redirect": "/cart/"}


# ---------- The grievance section and the footer ----------


@pytest.mark.django_db
def test_grievance_section_filled(client, fill, production):
    fill(**OFFICER)
    html = get(client, "/contact/")
    part = html[html.index('id="grievance"') : html.index('<footer class="site-footer">')]
    for text in (
        'href="tel:+914841111111"',
        'href="tel:+919847011111"',
        'href="mailto:care@example.com"',
        "Test Officer",
        "Manager",
        'href="tel:+914842222222"',
        'href="tel:+919847022222"',
        'href="mailto:officer@example.com"',
        "Test &lt;Legal&gt; Name Private Limited",
        "1 Head Office Road<br>Kochi 682001",
        "Branch One, Thrissur<br>Branch Two, Kollam",
    ):
        assert text in part, text
    assert BOX not in part and "How to make a complaint" not in part


@pytest.mark.django_db
def test_grievance_section_blank(client, settings):
    html = get(client, "/contact/")
    part = html[html.index('id="grievance"') :]
    assert part.count(BOX) == 4  # customer care, officer, business, how to complain
    settings.SHOW_SAMPLE_CONTENT = False
    assert 'id="grievance"' not in get(client, "/contact/")


@pytest.mark.django_db
def test_footer_legal_name_and_head_office(client, fill):
    fill(**OFFICER)
    html = get(client, "/shop/")
    assert "<p>Legal name: Test &lt;Legal&gt; Name Private Limited</p>" in html
    assert "<p>Head office: 1 Head Office Road, Kochi 682001</p>" in html
    fill(office_address="", address_line1="5 Showroom Road", city="Kochi")
    assert "<p>Head office: 5 Showroom Road, Kochi, Kerala</p>" in get(client, "/shop/")


@pytest.mark.django_db
def test_new_settings_in_the_admin(owner_client):  # noqa: F811
    values = {k: v for k, v in OFFICER.items() if k != "audit_date"} | {"audit_date": "2026-12-01"}
    response = owner_client.post(change_url(), settings_form(**values))
    assert response.status_code == 302, response.context["errors"]
    row = SiteSettings.objects.get()
    for name, value in OFFICER.items():
        saved = getattr(row, name)
        assert (saved.replace("\r", "") if isinstance(saved, str) else saved) == value, name


# ---------- launch_check ----------


def run_check():
    out = StringIO()
    try:
        call_command("launch_check", stdout=out)
        code = 0
    except SystemExit as stop:
        code = stop.code
    return out.getvalue(), code


@pytest.mark.django_db
@pytest.mark.parametrize("samples", [True, False])
def test_launch_check_lists_everything_missing(settings, samples):
    settings.SHOW_SAMPLE_CONTENT = samples
    text, code = run_check()
    assert code == 1
    for part in (
        "/careers/: still says",
        "Who we are: QNC's story",
        "About us: who we are",
        "/offers/: still says",
        "/terms/ Disputes:",
        "/warranty/ How to claim:",
        "Grievance officer's name:",
        "Ways to pay:",
        "prior-price rule",
        "Home page: shop by range, Sofas",
        "/home-interior/kitchen/: main photo",
        "Contact: the showroom",
        "Checkout is closed",
    ):
        assert part in text, part
    assert ("SHOW_SAMPLE_CONTENT is True" in text) is samples


@pytest.mark.django_db
def test_launch_check_drops_what_is_done(fill, monkeypatch):
    fill(**OFFICER)
    publish(monkeypatch, *URLS)
    text, _ = run_check()
    assert "/terms/" not in text and "Checkout is closed" not in text
    assert "Grievance officer's name" not in text and "Ways to pay" not in text


@pytest.mark.django_db
def test_decorative_photos_never_hold_up_the_launch(monkeypatch):
    """They are listed as warnings: with nothing else left, the check says the shop is ready."""
    text, code = run_check()
    assert "[!] Track your order: banner" in text and "[!] Order confirmation:" in text
    assert "[ ] Track your order" not in text and code == 1
    monkeypatch.setattr("core.management.commands.launch_check.report", lambda: [])
    text, code = run_check()
    assert "[!] Track your order: banner" in text and "Ready." in text and code == 0
