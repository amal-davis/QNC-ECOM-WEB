import uuid

import pytest
from django.core.cache import cache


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
