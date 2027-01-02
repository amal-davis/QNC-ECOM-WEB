"""Settings for anything that must not share data with the local development server: every test
run (pytest and "manage.py test", the planner's own tests included), tools/layout_check.py and
the GitHub Pages build.

The same as dev, but the cache is in the process's own memory. The site settings, rate-limit
counters, planner catalogue and sample order numbers it holds never reach Redis, and end with
the run.
"""

from .dev import *

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "tests",
    }
}

# Tasks run in the test process, so no worker is needed and nothing is put in the local queue.
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

# Whatever .env says, tests, the layout check and the Pages preview start on the samples. A test of
# the real catalogue sets "database" itself.
CATALOGUE_SOURCE = "sample"
