"""The planner gate (INTEGRATION.md section 4 and C10).

INSTALLED_APPS and the URLs are fixed when Django starts, so each case runs in a new process.
A fake planner package (tests/fake_planner) is importable in both cases, which proves the gate
itself keeps it out when PLANNER_ENABLED is False. The new processes use no database.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from django.conf import settings
from django.urls import get_resolver

FAKE_PLANNER = Path(__file__).parent / "fake_planner"

PROBE = """
import json, sys
import django
django.setup()
from django.conf import settings
from django.test import Client, RequestFactory
from django.test.utils import setup_test_environment
from django.urls import NoReverseMatch, reverse
from accounts.models import User
from core.admin_navigation import navigation

setup_test_environment()
client = Client()


def status(path):
    return client.get(path).status_code


def url(name):
    try:
        return reverse(name)
    except NoReverseMatch:
        return None


request = RequestFactory().get("/")
request.user = User(email="owner@example.com", is_active=True, is_staff=True, is_superuser=True)
import config.urls  # noqa: F401  the whole URL configuration is loaded by now

print(json.dumps({
    "installed": "planner" in settings.INSTALLED_APPS,
    "imported": "planner" in sys.modules,
    "page": status("/planner/"),
    "page_with_room": status("/planner/?room=kitchen"),
    "page_body": client.get("/planner/").content.decode(),
    "api": status("/api/planner/ping/"),
    "page_under_api_prefix": status("/api/planner/"),
    "api_under_page_prefix": status("/planner/ping/"),
    "editor_url": url("planner:editor"),
    "ping_url": url("planner_api:ping"),
    "sidebar": {
        str(g["title"]): [str(i["title"]) for i in g["items"]] for g in navigation(request)
    },
}))
"""


@pytest.mark.django_db
def test_changing_the_setting_in_a_test_leaves_the_urls_alone(client, settings):
    """conftest.py loads the URLs first, so tests pass in any order."""
    started_with = "planner" in settings.INSTALLED_APPS
    settings.PLANNER_ENABLED = not started_with
    assert client.get("/").status_code == 200
    prefixes = {str(url.pattern) for url in get_resolver().url_patterns}
    assert ("planner/" in prefixes) is started_with
    assert ("api/planner/" in prefixes) is started_with


def run_probe(enabled, fake=True):
    """fake=False leaves the fake planner out, so only a really installed one can be found."""
    env = os.environ | {
        "DJANGO_SETTINGS_MODULE": "config.settings.test",
        "PLANNER_ENABLED": str(enabled),
        "PYTHONPATH": str(FAKE_PLANNER) if fake else "",
    }
    result = subprocess.run(
        [sys.executable, "-c", PROBE],
        cwd=settings.BASE_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


@pytest.fixture(scope="module")
def disabled():
    return run_probe(False)


@pytest.fixture(scope="module")
def enabled():
    return run_probe(True)


def test_disabled_planner_is_not_installed_or_imported(disabled):
    assert disabled["installed"] is False
    assert disabled["imported"] is False


def test_disabled_planner_urls_return_404(disabled):
    assert disabled["page"] == 404
    assert disabled["api"] == 404
    assert disabled["editor_url"] is None
    assert disabled["ping_url"] is None


def test_disabled_planner_has_no_admin_group(disabled):
    assert "3D Planner" not in disabled["sidebar"]


def test_enabled_planner_is_installed(enabled):
    assert enabled["installed"] is True
    assert enabled["imported"] is True


def test_enabled_planner_urls_and_namespaces(enabled):
    assert enabled["page"] == 200
    assert enabled["page_body"] == "fake planner editor"
    assert enabled["api"] == 200
    assert enabled["editor_url"] == "/planner/"
    assert enabled["ping_url"] == "/api/planner/ping/"


def test_page_and_api_routes_do_not_appear_under_both_prefixes(enabled):
    assert enabled["page_under_api_prefix"] == 404
    assert enabled["api_under_page_prefix"] == 404


def test_enabled_planner_has_its_admin_group(enabled):
    assert enabled["sidebar"]["3D Planner"] == ["Designs"]
    assert list(enabled["sidebar"]) == ["Store", "Content", "Customers", "Settings", "3D Planner"]


def test_store_runs_without_the_planner():
    """As above without the fake: the store's own environment, planner installed or not."""
    probe = run_probe(False, fake=False)
    assert probe["installed"] is False
    assert probe["imported"] is False
    assert probe["page"] == probe["api"] == 404
