import logging

from django.conf import settings
from django.db import connection
from django.http import Http404, JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

logger = logging.getLogger(__name__)

HEALTH_TIMEOUT_SECONDS = 1


def home(request):
    from core import home_sample

    # The 3D section always shows; core.planner_cta decides its label and links.
    return render(request, "core/home.html", home_sample.get_home_content())


def coming_soon(request, title, **kwargs):
    """One placeholder for every page linked from the header and footer until it is built.

    Each URL passes its page title. Extra URL arguments, such as a category slug, are ignored.
    """
    return render(request, "pages/coming_soon.html", {"page_title": title})


def interior_room(request, room):
    """/home-interior/<room>/ (PRD page 5): kitchen, bedroom, dining and living, from the
    sample menu until S2. Any other room is a 404."""
    from core.nav_sample import rooms

    name = rooms().get(room)
    if name is None:
        raise Http404
    return coming_soon(request, title=name)


def ui_preview(request):
    """Every shared component in every state (docs/DESIGN.md). Only when DEBUG is True."""
    if not settings.DEBUG:
        raise Http404
    from core.ui_preview import preview_context

    return render(request, "core/ui_preview.html", preview_context(request))


@never_cache
@require_safe
def healthz(request):
    """200 if the database and Redis answer, otherwise 503. The response shows no details."""
    healthy = _database_ok() and _redis_ok()
    return JsonResponse(
        {"status": "ok" if healthy else "unavailable"}, status=200 if healthy else 503
    )


def _database_ok() -> bool:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return True
    except Exception as error:
        # The type only: database errors can name the user and host.
        logger.error("Health check: database unavailable (%s)", type(error).__name__)
        return False


def _redis_ok() -> bool:
    """Ping Redis directly, not through the cache, which hides Redis errors."""
    # Imported here, not at the top: under the autoreloader a module-level "import redis"
    # races with django_redis importing redis.connection in another thread, and redis 8.2.1
    # then fails with "partially initialized module 'redis.connection'".
    import redis

    for url in dict.fromkeys([settings.REDIS_CACHE_URL, settings.CELERY_BROKER_URL]):
        client = redis.Redis.from_url(
            url,
            socket_connect_timeout=HEALTH_TIMEOUT_SECONDS,
            socket_timeout=HEALTH_TIMEOUT_SECONDS,
            retry_on_timeout=False,
        )
        try:
            client.ping()
        except Exception as error:
            # Redis error messages name the host and port, never the password.
            logger.error("Health check: Redis unavailable (%s: %s)", type(error).__name__, error)
            return False
        finally:
            client.close()
    return True
