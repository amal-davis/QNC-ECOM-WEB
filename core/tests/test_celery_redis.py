"""Celery can reach Redis with only requirements.txt installed.

Celery's Redis transport imports "packaging". pytest installs that here, so a server was the only
place where it was missing. The extra, celery[redis], is what installs it there.
"""

import importlib
import re
from pathlib import Path

from celery import Celery
from django.conf import settings


def test_the_redis_transport_imports():
    transport = importlib.import_module("kombu.transport.redis")
    assert transport.redis is not None
    connection = Celery(broker="redis://127.0.0.1:6379/1").connection_for_write()
    assert isinstance(connection.transport, transport.Transport)


def test_requirements_install_the_redis_extra():
    text = (Path(settings.BASE_DIR) / "requirements.txt").read_text(encoding="utf-8")
    assert re.findall(r"^celery.*$", text, flags=re.M) == ["celery[redis]==5.7.0"]
