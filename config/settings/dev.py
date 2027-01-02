from .base import *

DEBUG = True
SHOW_SAMPLE_CONTENT = env.bool("SHOW_SAMPLE_CONTENT", default=True)
# Tasks run at once, so no worker is needed. CELERY_EAGER=False uses the real worker.
CELERY_TASK_ALWAYS_EAGER = env.bool("CELERY_EAGER", default=True)
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]
