"""Settings shared by staging and production. Every value that differs on a server is required."""

from .base import *

ALLOWED_HOSTS = env.list("ALLOWED_HOSTS")
# Full origins, such as https://staging.example.com, separated by commas.
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS")

# HTTPS only. Nginx ends TLS and always sets X-Forwarded-Proto, overwriting any value the
# client sent, so Django can trust it. Gunicorn listens only on a Unix socket that Nginx can
# reach, so no request gets to Django any other way.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
# The visitor's IP address, for the login, register and reset limits: Nginx always sets
# X-Real-IP to the connecting address, replacing any value the browser sent.
TRUST_X_REAL_IP = True
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
# HSTS starts short, so a TLS mistake can be undone quickly. docs/DEPLOYMENT.md says when to
# raise it. includeSubDomains and preload stay off: they are decisions for the client's main
# domain, not for staging.
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=3600)
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False

ADMIN_URL = env("ADMIN_URL")
if ADMIN_URL == "admin/":
    raise ImproperlyConfigured("Set ADMIN_URL to a non-default path on servers (PRD section 6).")

REDIS_CACHE_URL = env("REDIS_CACHE_URL")
CACHES["default"]["LOCATION"] = REDIS_CACHE_URL
CELERY_BROKER_URL = env("CELERY_BROKER_URL")
# The planner checks uploaded 3D models in a Celery task. Without a broker it would run that in
# the web request, which is for local development only (INTEGRATION.md C14).
if PLANNER_ENABLED and not CELERY_BROKER_URL.strip():
    raise ImproperlyConfigured(
        "Set CELERY_BROKER_URL: with PLANNER_ENABLED, a server needs a Celery broker."
    )

# Email through SMTP, such as smtp+tls://user:password@smtp.example.com:587 (django-environ).
# Password reset links are sent this way.
vars().update(env.email_url("EMAIL_URL"))
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL")
SERVER_EMAIL = DEFAULT_FROM_EMAIL

# JSON only. The browsable API is for local development.
REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}

# S3-compatible buckets for uploads (DATA_MODEL.md section 11). Static files stay on the server,
# collected by the deploy script and served by Nginx.
S3_CONNECTION = {
    "endpoint_url": env("S3_ENDPOINT_URL", default=None),
    "region_name": env("S3_REGION", default=None),
    "access_key": env("S3_ACCESS_KEY_ID"),
    "secret_key": env("S3_SECRET_ACCESS_KEY"),
    "file_overwrite": False,
}
STORAGES = {
    "default": {
        "BACKEND": "core.storage.PublicS3Storage",
        "OPTIONS": {
            **S3_CONNECTION,
            "bucket_name": env("S3_PUBLIC_BUCKET"),
            # The CDN domain in front of the public bucket, if there is one.
            "custom_domain": env("S3_PUBLIC_DOMAIN", default=None),
            "querystring_auth": False,
        },
    },
    "private": {
        # A separate bucket with no public access and no CDN. URLs are signed, for 5 minutes.
        "BACKEND": "core.storage.PrivateS3Storage",
        "OPTIONS": {**S3_CONNECTION, "bucket_name": env("S3_PRIVATE_BUCKET")},
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.ManifestStaticFilesStorage",
    },
}
