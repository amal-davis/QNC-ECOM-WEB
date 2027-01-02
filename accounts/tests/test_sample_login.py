"""create_sample_login is for development only, and launch_check finds what it leaves."""

from io import StringIO
from pathlib import Path

import pytest
from django.conf import settings as django_settings
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command

from accounts.management.commands.create_sample_login import EMAIL
from core.launch import report
from core.tests.test_settings import SERVER_ENV, load_settings

BASE_DIR = Path(django_settings.BASE_DIR)
pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def development(settings, monkeypatch):
    settings.DEBUG = True
    settings.SHOW_SAMPLE_CONTENT = True
    monkeypatch.setenv("DJANGO_SETTINGS_MODULE", "config.settings.dev")


def run():
    out = StringIO()
    call_command("create_sample_login", stdout=out)
    return out.getvalue().split("Password:")[1].strip()


def users():
    return get_user_model().objects.filter(email=EMAIL)


def test_makes_a_plain_customer_who_can_log_in(client):
    first = run()
    user = users().get()
    assert not user.is_staff and not user.is_superuser
    assert client.login(username=EMAIL, password=first)
    assert "Showing 1–10 of 24 orders" in client.get("/accounts/orders/").content.decode()
    # Again: the same account with a new password.
    second = run()
    assert second != first and users().count() == 1
    assert users().get().check_password(second)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"SHOW_SAMPLE_CONTENT": False}, "SHOW_SAMPLE_CONTENT is False"),
        ({"DEBUG": False}, "DEBUG is False"),
        ("config.settings.staging", "not the development settings (config.settings.staging)"),
        ("config.settings.prod", "not the development settings (config.settings.prod)"),
        ("", "not the development settings (none set)"),
    ],
)
def test_refuses_anywhere_else_and_says_so(settings, monkeypatch, change, reason):
    if isinstance(change, dict):
        for name, value in change.items():
            setattr(settings, name, value)
    else:
        monkeypatch.setenv("DJANGO_SETTINGS_MODULE", change)
    with pytest.raises(CommandError) as problem:
        run()
    assert "development only" in str(problem.value) and reason in str(problem.value)
    assert "Nothing was changed" in str(problem.value)
    assert not users().exists()


@pytest.mark.parametrize("name", ["staging", "prod"])
def test_refuses_with_the_real_server_settings(name):
    """The command as typed on a server, with that server's own settings module."""
    code = (
        "import django; django.setup();"
        "from django.core.management import execute_from_command_line as run;"
        "run(['manage.py', 'create_sample_login'])"
    )
    result = load_settings(name, code=code, **SERVER_ENV)
    assert result.returncode == 1, result.stderr
    assert "development only" in result.stderr and f"config.settings.{name}" in result.stderr


def test_a_staff_account_is_left_alone():
    get_user_model().objects.create_superuser(EMAIL, "teak-almirah-42")
    with pytest.raises(CommandError, match="staff account"):
        run()
    assert users().get().check_password("teak-almirah-42")


def test_nothing_runs_it_automatically():
    files = [
        *BASE_DIR.glob("*/migrations/*.py"),
        *BASE_DIR.glob("*/fixtures/*"),
        *(path for path in (BASE_DIR / "deploy").rglob("*") if path.is_file()),
    ]
    assert files
    for file in files:
        text = file.read_text(encoding="utf-8", errors="ignore")
        assert "create_sample_login" not in text and EMAIL not in text, file


def test_launch_check_fails_while_an_example_account_exists():
    title = "Test accounts (@example.com)"
    create = get_user_model().objects.create_user
    create("asha@qnc.example", "teak-almirah-42")
    create("asha@notexample.com", "teak-almirah-42")
    assert title not in dict(report())
    create("Someone@Example.com", "teak-almirah-42")
    assert dict(report())[title] == ["someone@example.com: delete this test account"]
    with pytest.raises(SystemExit) as stop:
        out = StringIO()
        call_command("launch_check", stdout=out)
    assert stop.value.code == 1 and "[ ] someone@example.com" in out.getvalue()
