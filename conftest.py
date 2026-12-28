from importlib import import_module

import pytest
from django.conf import settings as django_settings
from django.core.cache import cache


@pytest.fixture(autouse=True, scope="session")
def urls_loaded_with_the_real_settings():
    """Load the URLs before any test changes a setting.

    config/urls.py reads PLANNER_ENABLED once, when it is first loaded. Without this, the first
    test to open a page with the planner switched off would leave every later test without the
    planner's URLs. The `settings` fixture already puts the setting itself back after each test,
    so tests pass in any order.
    """
    import_module(django_settings.ROOT_URLCONF)


@pytest.fixture(autouse=True, scope="session")
def tests_have_their_own_cache():
    """Stop before any test clears or fills the local development cache."""
    backend = django_settings.CACHES["default"]["BACKEND"]
    if not backend.endswith("LocMemCache"):
        pytest.exit(f"Run the tests with config.settings.test: the cache is {backend}.", 1)


@pytest.fixture(autouse=True)
def isolated_cache(tests_have_their_own_cache):
    """Start each test with an empty cache. It is in this process's memory
    (config/settings/test.py), so parallel runs and the development server have their own."""
    cache.clear()
    yield
    cache.clear()
