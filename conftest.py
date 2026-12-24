import uuid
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


@pytest.fixture(autouse=True)
def isolated_cache(settings):
    """Give each test its own key prefix in Redis, then delete what it wrote.

    No test can see data left in the cache by another test, by a parallel test run, or by the
    local development server, and the development cache is never cleared by a test.
    """
    caches = {name: dict(config) for name, config in settings.CACHES.items()}
    for config in caches.values():
        config["KEY_PREFIX"] = f"test:{uuid.uuid4().hex}"
    settings.CACHES = caches
    yield
    cache.delete_pattern("*")


@pytest.fixture(autouse=True, scope="session")
def celery_tasks_run_eagerly():
    """Tasks run in the test process, so no worker or broker is needed."""
    from config.celery import app

    app.conf.task_always_eager = True
    app.conf.task_eager_propagates = True
