"""Tests never use the local Redis cache of the development server (config/settings/test.py)."""

import os
import re
import subprocess
import sys
import uuid
from urllib.parse import urlsplit

import pytest
from django.conf import settings
from django.core.cache import cache

from accounts import ratelimit
from config.settings import dev
from core.models import SiteSettings

# Which cache a "manage.py test" run gets, without running any tests.
MANAGE_TEST = """
import sys
from unittest import mock
import manage
def show(argv):
    from django.conf import settings
    print(settings.CACHES["default"]["BACKEND"], settings.CELERY_TASK_ALWAYS_EAGER)
sys.argv = ["manage.py", "test", "planner"]
with mock.patch("django.core.management.execute_from_command_line", show):
    manage.main()
"""


def test_the_test_cache_is_not_the_dev_cache():
    assert dev.CACHES["default"]["BACKEND"] == "django_redis.cache.RedisCache"
    for name, config in settings.CACHES.items():
        assert config["BACKEND"].endswith(".LocMemCache"), name
        for theirs in dev.CACHES.values():
            assert config["LOCATION"] != theirs["LOCATION"], name
    assert type(cache._connections["default"]).__name__ == "LocMemCache"


@pytest.mark.parametrize("window", [None, "config.settings.dev"])
def test_manage_py_test_has_its_own_cache(window):
    """How the planner's own tests run, also in a window that names the dev settings."""
    env = {k: v for k, v in os.environ.items() if k != "DJANGO_SETTINGS_MODULE"}
    if window:
        env["DJANGO_SETTINGS_MODULE"] = window
    result = subprocess.run(
        [sys.executable, "-c", MANAGE_TEST],
        cwd=settings.BASE_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.split() == ["django.core.cache.backends.locmem.LocMemCache", "True"]


def test_pytest_and_the_tools_name_the_test_settings():
    def text(name):
        return (settings.BASE_DIR / name).read_text(encoding="utf-8")

    # --ds wins over DJANGO_SETTINGS_MODULE in the environment.
    assert "--ds=config.settings.test" in text("pyproject.toml")
    for name in ("tools/layout_check.py", "scripts/build_pages.py"):
        assert set(re.findall(r"config\.settings\.\w+", text(name))) == {"config.settings.test"}


@pytest.fixture
def real_redis(settings):
    """The servers' cache backend, in a Redis database that nothing else uses."""
    url = urlsplit(settings.REDIS_CACHE_URL)._replace(path="/15").geturl()
    assert url not in (settings.REDIS_CACHE_URL, settings.CELERY_BROKER_URL)
    prefix = f"test:{uuid.uuid4().hex}"
    settings.CACHES = {"default": {**dev.CACHES["default"], "LOCATION": url, "KEY_PREFIX": prefix}}
    yield
    cache.delete_pattern("*")


@pytest.mark.django_db
def test_site_settings_and_limits_work_on_redis(real_redis):
    """The other tests use memory, so this is the one that runs the real backend."""
    SiteSettings.objects.create(pk=1, business_name="Test Furniture")
    SiteSettings.load()
    assert cache.get(SiteSettings.CACHE_KEY).business_name == "Test Furniture"
    limit = ratelimit.Limit("test", 2, 60)
    ratelimit.hit(limit, "a")
    assert not ratelimit.blocked(limit, "a")
    ratelimit.hit(limit, "a")
    assert ratelimit.blocked(limit, "a")
    assert 0 < cache.ttl(ratelimit._key(limit, "a")) <= 60
    ratelimit.clear(limit, "a")
    assert not ratelimit.blocked(limit, "a")
