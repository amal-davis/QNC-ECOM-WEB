import os
import subprocess
import sys

import pytest
from django.conf import settings

SHOW = (
    "from django.conf import settings as s;"
    "print(s.DEBUG, s.PLANNER_ENABLED, s.SELLER_STATE_CODE, s.ALLOWED_HOSTS)"
)


def load_settings(name, **variables):
    """Load settings in a new process, with a blank .env so local values can't leak in."""
    code = "import environ; environ.Env.read_env = lambda *a, **k: None;" + SHOW
    system = {k: v for k, v in os.environ.items() if k in {"PATH", "SYSTEMROOT"}}
    required = {"SECRET_KEY": "x", "DB_NAME": "x", "DB_USER": "x", "DB_PASSWORD": "x"}
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=settings.BASE_DIR,
        env=system | required | {"DJANGO_SETTINGS_MODULE": f"config.settings.{name}"} | variables,
        capture_output=True,
        text=True,
    )


def test_store_defaults():
    result = load_settings("dev")
    assert result.stdout.split(" ", 3)[:3] == ["True", "False", "32"], result.stderr


def test_store_settings_can_be_changed_by_environment():
    result = load_settings("dev", PLANNER_ENABLED="True", SELLER_STATE_CODE="29")
    assert result.stdout.split(" ", 3)[:3] == ["True", "True", "29"], result.stderr


@pytest.mark.parametrize("name", ["staging", "prod"])
def test_servers_never_run_in_debug_and_need_allowed_hosts(name):
    result = load_settings(name, ALLOWED_HOSTS="shop.example.com")
    assert result.stdout.strip() == "False False 32 ['shop.example.com']", result.stderr
    assert "ALLOWED_HOSTS" in load_settings(name).stderr
