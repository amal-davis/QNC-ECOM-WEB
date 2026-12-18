import logging

import pytest
from django.db import OperationalError

from core import views

# A port with nothing listening, and a password that must never be logged or shown.
REDIS_DOWN = "redis://:s3cret-password@127.0.0.1:1/0"


@pytest.mark.django_db
def test_healthy(client):
    response = client.get("/healthz/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "no-cache" in response["Cache-Control"]


@pytest.mark.django_db
def test_head_is_allowed_and_post_is_not(client):
    assert client.head("/healthz/").status_code == 200
    assert client.post("/healthz/").status_code == 405


@pytest.mark.django_db
@pytest.mark.parametrize("setting", ["REDIS_CACHE_URL", "CELERY_BROKER_URL"])
def test_redis_down_gives_503_without_details(client, settings, caplog, setting):
    setattr(settings, setting, REDIS_DOWN)
    with caplog.at_level(logging.ERROR, "core.views"):
        response = client.get("/healthz/")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
    assert "Redis unavailable" in caplog.text
    assert "s3cret" not in caplog.text
    assert "s3cret" not in response.content.decode()


@pytest.mark.django_db
def test_redis_is_checked_directly_not_through_the_cache(client, settings):
    # The cache would hide this outage, because SiteSettings falls back to the database.
    settings.REDIS_CACHE_URL = REDIS_DOWN
    assert settings.CACHES["default"]["LOCATION"] != REDIS_DOWN
    assert client.get("/healthz/").status_code == 503


@pytest.mark.django_db
def test_redis_check_is_quick(client, settings):
    import time

    settings.REDIS_CACHE_URL = "redis://10.255.255.1:6379/0"  # not routable: connect times out
    started = time.monotonic()
    assert client.get("/healthz/").status_code == 503
    assert time.monotonic() - started < views.HEALTH_TIMEOUT_SECONDS + 1.5


@pytest.mark.django_db
def test_database_down_gives_503_without_details(client, monkeypatch, caplog):
    class BrokenConnection:
        def cursor(self):
            raise OperationalError(1045, "Access denied for user 'qnc_ecom'@'localhost'")

    monkeypatch.setattr(views, "connection", BrokenConnection())
    with caplog.at_level(logging.ERROR, "core.views"):
        response = client.get("/healthz/")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
    assert "database unavailable (OperationalError)" in caplog.text
    assert "qnc_ecom" not in caplog.text


def test_healthz_does_not_need_login_or_site_settings(client, django_assert_num_queries, db):
    with django_assert_num_queries(1):  # SELECT 1
        assert client.get("/healthz/").status_code == 200
