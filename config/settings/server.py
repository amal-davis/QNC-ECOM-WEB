"""Settings shared by staging and production. Every value that differs on a server is required."""

from .base import *

ALLOWED_HOSTS = env.list("ALLOWED_HOSTS")

SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

ADMIN_URL = env("ADMIN_URL")
if ADMIN_URL == "admin/":
    raise ImproperlyConfigured("Set ADMIN_URL to a non-default path on servers (PRD section 6).")

REDIS_CACHE_URL = env("REDIS_CACHE_URL")
CACHES["default"]["LOCATION"] = REDIS_CACHE_URL
CELERY_BROKER_URL = env("CELERY_BROKER_URL")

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
        "BACKEND": "storages.backends.s3.S3Storage",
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
