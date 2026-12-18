import logging

import pytest
from django.conf import settings
from django.contrib.sessions.models import Session

from accounts.models import User
from config.celery import app
from core.tasks import ping


def test_test_task_runs_eagerly_in_tests():
    assert app.conf.task_always_eager is True
    assert ping.delay().get() == "pong"


def test_celery_reads_django_settings():
    assert app.conf.broker_url == settings.CELERY_BROKER_URL
    assert app.conf.timezone == "Asia/Kolkata"
    assert app.conf.beat_scheduler == "django_celery_beat.schedulers:DatabaseScheduler"
    assert "core.tasks.ping" in app.tasks


def test_logging_goes_to_stdout():
    handler = settings.LOGGING["handlers"]["stdout"]
    assert handler["class"] == "logging.StreamHandler"
    assert handler["stream"] == "ext://sys.stdout"
    assert "stdout" in [h.name for h in logging.getLogger().handlers]
    assert "stdout" in [h.name for h in logging.getLogger("django").handlers]


def test_sql_and_its_parameters_are_never_logged():
    assert logging.getLogger("django.db.backends").getEffectiveLevel() >= logging.WARNING


@pytest.mark.django_db
def test_sessions_are_stored_in_the_database(client):
    assert settings.SESSION_ENGINE == "django.contrib.sessions.backends.db"
    client.force_login(User.objects.create_user("buyer@example.com", "a-Long-test-passw0rd"))
    assert Session.objects.filter(session_key=client.session.session_key).exists()
