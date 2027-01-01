import json
import os
import subprocess
import sys

import pytest
from django.conf import settings

SHOW = (
    "from django.conf import settings as s;"
    "print(s.DEBUG, s.PLANNER_ENABLED, s.SELLER_STATE_CODE, s.ALLOWED_HOSTS)"
)

# Everything a server needs. Placeholder values only.
SERVER_ENV = {
    "ALLOWED_HOSTS": "shop.example.com",
    "CSRF_TRUSTED_ORIGINS": "https://shop.example.com",
    "ADMIN_URL": "staff-test/",
    "REDIS_CACHE_URL": "redis://127.0.0.1:6379/0",
    "CELERY_BROKER_URL": "redis://127.0.0.1:6379/1",
    "S3_ACCESS_KEY_ID": "test-key",
    "S3_SECRET_ACCESS_KEY": "test-secret",
    "S3_PUBLIC_BUCKET": "public-bucket",
    "S3_PRIVATE_BUCKET": "private-bucket",
    "EMAIL_URL": "smtp+tls://user:pass@smtp.example.com:587",
    "DEFAULT_FROM_EMAIL": "Shop <no-reply@example.com>",
}


def load_settings(name, code=SHOW, **variables):
    """Load settings in a new process, with a blank .env so local values can't leak in."""
    code = "import environ; environ.Env.read_env = lambda *a, **k: None;" + code
    system = {k: v for k, v in os.environ.items() if k in {"PATH", "SYSTEMROOT"}}
    required = {"SECRET_KEY": "x", "DB_NAME": "x", "DB_USER": "x", "DB_PASSWORD": "x"}
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=settings.BASE_DIR,
        env=system | required | {"DJANGO_SETTINGS_MODULE": f"config.settings.{name}"} | variables,
        capture_output=True,
        text=True,
    )


def load_json(name, expression, **variables):
    code = (
        "import json, django; django.setup(); from django.conf import settings as s;"
        f"print(json.dumps({expression}, default=str))"
    )
    result = load_settings(name, code=code, **variables)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_store_defaults():
    result = load_settings("dev")
    assert result.stdout.split(" ", 3)[:3] == ["True", "False", "32"], result.stderr


def test_store_settings_can_be_changed_by_environment():
    result = load_settings("dev", PLANNER_ENABLED="True", SELLER_STATE_CODE="29")
    assert result.stdout.split(" ", 3)[:3] == ["True", "True", "29"], result.stderr


@pytest.mark.parametrize("name", ["staging", "prod"])
def test_servers_never_run_in_debug(name):
    result = load_settings(name, **SERVER_ENV)
    assert result.stdout.strip() == "False False 32 ['shop.example.com']", result.stderr


@pytest.mark.parametrize("name", ["staging", "prod"])
@pytest.mark.parametrize("variable", sorted(SERVER_ENV))
def test_servers_require_each_setting(name, variable):
    env = {k: v for k, v in SERVER_ENV.items() if k != variable}
    result = load_settings(name, **env)
    assert result.returncode != 0
    assert variable in result.stderr


@pytest.mark.parametrize("name", ["staging", "prod"])
def test_servers_refuse_the_default_admin_url(name):
    result = load_settings(name, **(SERVER_ENV | {"ADMIN_URL": "admin/"}))
    assert "non-default path" in result.stderr


@pytest.mark.parametrize("name", ["staging", "prod"])
@pytest.mark.parametrize("broker", ["", " "])
def test_servers_with_the_planner_refuse_to_start_without_a_broker(name, broker):
    """INTEGRATION.md C14: the planner's 3D model checks never run in a web request there."""
    env = SERVER_ENV | {"CELERY_BROKER_URL": broker}
    result = load_settings(name, **env, PLANNER_ENABLED="True")
    assert result.returncode != 0
    assert "a server needs a Celery broker" in result.stderr
    # Only with the planner. Without the variable at all, a server never starts (above).
    assert load_settings(name, **env, PLANNER_ENABLED="False").returncode == 0
    with_broker = load_settings(name, **SERVER_ENV, PLANNER_ENABLED="True")
    assert with_broker.returncode == 0, with_broker.stderr


def test_dev_with_the_planner_starts_without_a_broker():
    result = load_settings("dev", PLANNER_ENABLED="True", CELERY_BROKER_URL="")
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("admin_url", ["/staff/", "staff"])
def test_admin_url_must_be_a_relative_path_ending_in_slash(admin_url):
    assert "ADMIN_URL must end with /" in load_settings("dev", ADMIN_URL=admin_url).stderr


def test_dev_uses_the_local_docker_redis():
    expression = "[s.CACHES['default']['LOCATION'], s.CELERY_BROKER_URL]"
    assert load_json("dev", expression, REDIS_PORT="6380") == [
        "redis://127.0.0.1:6380/0",
        "redis://127.0.0.1:6380/1",
    ]


def test_dev_defaults_for_admin_and_files():
    expression = (
        "[s.ADMIN_URL, s.STORAGES['default']['BACKEND'], s.STORAGES['private']['BACKEND'],"
        " s.REST_FRAMEWORK['DEFAULT_RENDERER_CLASSES']]"
    )
    assert load_json("dev", expression) == [
        "admin/",
        "django.core.files.storage.FileSystemStorage",
        "core.storage.PrivateFileSystemStorage",
        [
            "rest_framework.renderers.JSONRenderer",
            "rest_framework.renderers.BrowsableAPIRenderer",
        ],
    ]


@pytest.mark.parametrize("name", ["staging", "prod"])
def test_servers_use_buckets_and_no_browsable_api(name):
    expression = (
        "{'renderers': s.REST_FRAMEWORK['DEFAULT_RENDERER_CLASSES'],"
        " 'auth': s.REST_FRAMEWORK['DEFAULT_AUTHENTICATION_CLASSES'],"
        " 'permissions': s.REST_FRAMEWORK['DEFAULT_PERMISSION_CLASSES'],"
        " 'storages': {k: v['BACKEND'] for k, v in s.STORAGES.items()},"
        " 'private_bucket': s.STORAGES['private']['OPTIONS']['bucket_name'],"
        " 'public_bucket': s.STORAGES['default']['OPTIONS']['bucket_name'],"
        " 'cache': s.CACHES['default']['LOCATION'], 'broker': s.CELERY_BROKER_URL,"
        " 'sessions': s.SESSION_ENGINE}"
    )
    assert load_json(name, expression, **SERVER_ENV) == {
        "renderers": ["rest_framework.renderers.JSONRenderer"],
        "auth": ["rest_framework.authentication.SessionAuthentication"],
        "permissions": ["rest_framework.permissions.IsAuthenticated"],
        "storages": {
            "default": "core.storage.PublicS3Storage",
            "private": "core.storage.PrivateS3Storage",
            "staticfiles": "django.contrib.staticfiles.storage.ManifestStaticFilesStorage",
        },
        "private_bucket": "private-bucket",
        "public_bucket": "public-bucket",
        "cache": "redis://127.0.0.1:6379/0",
        "broker": "redis://127.0.0.1:6379/1",
        "sessions": "django.contrib.sessions.backends.db",
    }


@pytest.mark.parametrize("name", ["staging", "prod"])
def test_server_private_storage_gives_no_public_url(name):
    code = (
        "import django; django.setup();"
        "from django.core.files.storage import storages;"
        "from core.storage import PublicUrlNotAllowed;\n"
        "try:\n    storages['private'].url('invoices/INV-1.pdf')\n"
        "except PublicUrlNotAllowed:\n    print('refused')\n"
        "else:\n    print('public url given')\n"
    )
    result = load_settings(name, code=code, **SERVER_ENV)
    assert result.stdout.strip() == "refused", result.stderr


@pytest.mark.parametrize("name", ["staging", "prod"])
def test_servers_are_https_only_behind_nginx(name):
    expression = (
        "[s.SECURE_PROXY_SSL_HEADER, s.SECURE_SSL_REDIRECT, s.SESSION_COOKIE_SECURE,"
        " s.CSRF_COOKIE_SECURE, s.CSRF_TRUSTED_ORIGINS, s.SECURE_HSTS_SECONDS,"
        " s.SECURE_HSTS_INCLUDE_SUBDOMAINS, s.SECURE_HSTS_PRELOAD]"
    )
    assert load_json(name, expression, **SERVER_ENV) == [
        ["HTTP_X_FORWARDED_PROTO", "https"],
        True,
        True,
        True,
        ["https://shop.example.com"],
        3600,
        False,
        False,
    ]


def test_hsts_time_comes_from_the_environment():
    env = SERVER_ENV | {"SECURE_HSTS_SECONDS": "86400"}
    assert load_json("staging", "s.SECURE_HSTS_SECONDS", **env) == 86400


@pytest.mark.parametrize("name", ["staging", "prod"])
def test_servers_read_the_ip_only_from_x_real_ip_and_send_email_by_smtp(name):
    expression = "[s.TRUST_X_REAL_IP, s.EMAIL_BACKEND, s.EMAIL_HOST, s.DEFAULT_FROM_EMAIL]"
    assert load_json(name, expression, **SERVER_ENV) == [
        True,
        "django.core.mail.backends.smtp.EmailBackend",
        "smtp.example.com",
        "Shop <no-reply@example.com>",
    ]


def test_dev_reads_remote_addr_and_prints_email():
    expression = "[s.TRUST_X_REAL_IP, s.EMAIL_BACKEND]"
    assert load_json("dev", expression) == [
        False,
        "django.core.mail.backends.console.EmailBackend",
    ]
