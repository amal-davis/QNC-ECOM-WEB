"""Settings shared by every environment. Values that differ come from the environment.

dev.py is for local development. staging.py and prod.py build on server.py, which requires
real values for everything that differs on a server.
"""

import mimetypes
from pathlib import Path

import environ
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
# Real environment variables win over the .env file.
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("SECRET_KEY")
DEBUG = False
ALLOWED_HOSTS = []

# Owned by the store and read by the planner (INTEGRATION.md section 10).
PLANNER_ENABLED = env.bool("PLANNER_ENABLED", default=False)
SELLER_STATE_CODE = env("SELLER_STATE_CODE", default="32")
# Sample content that must never reach real customers, such as the home page's sample
# reviews. True in dev and staging (by default), always False in production (prod.py).
SHOW_SAMPLE_CONTENT = env.bool("SHOW_SAMPLE_CONTENT", default=False)
# Where the shop's products come from (docs/S2_PLAN.md section 5): "sample" (catalog/sample.py) or
# "database" (the real catalogue). Production refuses "database" for now (prod.py).
CATALOGUE_SOURCE = env("CATALOGUE_SOURCE", default="sample")
if CATALOGUE_SOURCE not in ("sample", "database"):
    raise ImproperlyConfigured(
        f'CATALOGUE_SOURCE is {CATALOGUE_SOURCE!r}. It must be "sample" or "database".'
    )

INSTALLED_APPS = [
    # Unfold must come before django.contrib.admin.
    "unfold",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "django_celery_beat",
    "core",
    "accounts",
    "catalog",
    "cart",
    "orders",
    "payments",
    "content",
    "notifications",
]
# The planner gate (INTEGRATION.md section 4 and C10). With PLANNER_ENABLED False, nothing in
# the project imports the planner. config/urls.py includes its URLs under the same condition.
if PLANNER_ENABLED:
    INSTALLED_APPS.append("planner")

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "core.middleware.PersonalPagesMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.site",
            ],
        },
    },
]

# Tests use this connection too, so they run on MySQL and never on SQLite.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": env("DB_NAME"),
        "USER": env("DB_USER"),
        "PASSWORD": env("DB_PASSWORD"),
        "HOST": env("DB_HOST", default="127.0.0.1"),
        "PORT": env("DB_PORT", default="3306"),
        "OPTIONS": {
            "charset": "utf8mb4",
            "collation": "utf8mb4_0900_ai_ci",
            # Adds strict mode to the server's own modes instead of replacing them.
            "init_command": "SET sql_mode = CONCAT(@@sql_mode, ',STRICT_TRANS_TABLES')",
        },
        "TEST": {
            "CHARSET": "utf8mb4",
            "COLLATION": "utf8mb4_0900_ai_ci",
        },
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Log in, register and password reset (accounts/, PRD ACC-01 to ACC-03). The planner sends
# people to LOGIN_URL with ?next= (INTEGRATION.md C11).
LOGIN_URL = "/accounts/login/"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/"
# A reset link works once, for 24 hours.
PASSWORD_RESET_TIMEOUT = 24 * 60 * 60
# The visitor's IP address for the rate limits (accounts/ratelimit.py): REMOTE_ADDR locally;
# behind Nginx on servers, only X-Real-IP (server.py). X-Forwarded-For is never read.
TRUST_X_REAL_IP = False

# Email. Locally it is printed to the console; servers send through SMTP (server.py).
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="QNC Interior <no-reply@localhost>")

# Sessions stay in the database, so a Redis outage never logs anyone out.
SESSION_ENGINE = "django.contrib.sessions.backends.db"

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

# The admin lives at a URL set by environment variable. server.py refuses the default.
ADMIN_URL = env("ADMIN_URL", default="admin/")
if not ADMIN_URL.endswith("/") or ADMIN_URL.startswith("/"):
    raise ImproperlyConfigured("ADMIN_URL must end with / and must not start with /.")

# Files. Local folders here; server.py switches default and private to S3-compatible buckets.
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
# Site-wide CSS, JavaScript, fonts and brand images (docs/DESIGN.md).
STATICFILES_DIRS = [BASE_DIR / "static"]
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
# Never served by Django or Nginx. Private files are only ever handed out after a permission
# check (DATA_MODEL.md section 11).
PRIVATE_MEDIA_ROOT = BASE_DIR / "private_media"
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "private": {
        "BACKEND": "core.storage.PrivateFileSystemStorage",
        "OPTIONS": {"location": PRIVATE_MEDIA_ROOT},
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}

# 3D models, which Python may not know. Registered for runserver, and set on every upload to
# the public bucket (core.storage.PublicS3Storage).
MODEL_CONTENT_TYPES = {".glb": "model/gltf-binary", ".usdz": "model/vnd.usdz+zip"}
for _extension, _content_type in MODEL_CONTENT_TYPES.items():
    mimetypes.add_type(_content_type, _extension)
# Product photo sizes (catalog.product_pictures): the server's own list may not have them.
mimetypes.add_type("image/avif", ".avif")
mimetypes.add_type("image/webp", ".webp")

# Redis. The defaults match docker-compose.yml, for local development only. server.py requires
# both URLs.
REDIS_PORT = env("REDIS_PORT", default="6380")
REDIS_CACHE_URL = env("REDIS_CACHE_URL", default=f"redis://127.0.0.1:{REDIS_PORT}/0")
CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": REDIS_CACHE_URL,
        "KEY_PREFIX": "qnc",
        # Short timeouts, so a Redis outage slows a page by about a second, not minutes.
        "OPTIONS": {"SOCKET_CONNECT_TIMEOUT": 1, "SOCKET_TIMEOUT": 1},
    }
}

# Celery. Tasks are sent as JSON. No result backend: tasks record their own results.
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default=f"redis://127.0.0.1:{REDIS_PORT}/1")
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
# True runs each task at once, in the program that starts it. Only dev.py and test.py do that.
CELERY_TASK_ALWAYS_EAGER = False
CELERY_TASK_IGNORE_RESULT = True
CELERY_TIMEZONE = TIME_ZONE
CELERY_BEAT_SCHEDULER = "django_celery_beat.schedulers:DatabaseScheduler"
# Keep the logging set up below, instead of Celery's own.
CELERY_WORKER_HIJACK_ROOT_LOGGER = False

# Django REST framework. server.py turns off the browsable API.
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        # Same-domain sessions, with CSRF checks on unsafe methods (INTEGRATION.md section 2).
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
}

# Admin (Django Unfold). The sidebar is built per request by core.admin_navigation, so it
# shows only what the user may see, and "3D Planner" only when PLANNER_ENABLED is True.
UNFOLD = {
    "SITE_TITLE": "Store admin",
    "SITE_HEADER": "Store admin",
    "SIDEBAR": {
        "show_search": False,
        "show_all_applications": False,
        "navigation": "core.admin_navigation.navigation",
    },
}

# Logging to stdout, for systemd's journal on the servers. Nothing here logs request bodies,
# headers, SQL parameters or form data, so passwords, tokens and personal data stay out.
LOG_LEVEL = env("LOG_LEVEL", default="INFO")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "plain": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"},
    },
    "handlers": {
        "stdout": {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stdout",
            "formatter": "plain",
        },
    },
    "root": {"handlers": ["stdout"], "level": LOG_LEVEL},
    "loggers": {
        # Replaces Django's default handlers, which email admins and print only in DEBUG.
        "django": {"handlers": ["stdout"], "level": LOG_LEVEL, "propagate": False},
        # SQL with its parameters can contain personal data. Never log it.
        "django.db.backends": {"handlers": ["stdout"], "level": "WARNING", "propagate": False},
    },
}
