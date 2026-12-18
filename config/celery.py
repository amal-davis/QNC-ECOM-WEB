"""The Celery app. Settings come from Django settings starting with CELERY_.

On Windows, run the local worker with --pool=solo (see README.md). Servers use the normal pool.
"""

import os

from celery import Celery

# The same default as wsgi.py. Set DJANGO_SETTINGS_MODULE for local development.
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")

app = Celery("config")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
