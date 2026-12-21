from django.conf import settings
from django.utils.functional import SimpleLazyObject

from core.models import SiteSettings
from core.planner_cta import planner_cta


def site(request):
    return {
        # Loaded only if a template uses it.
        "site_settings": SimpleLazyObject(SiteSettings.load),
        "PLANNER_ENABLED": settings.PLANNER_ENABLED,
        # The "Plan your space in 3D" label, button and links (core.planner_cta). Lazy, so
        # pages that do not use it (and URL setups without "home") never build it.
        "planner_cta": SimpleLazyObject(planner_cta),
        # The header's mega menu and drawer (core.nav_sample until S2). Lazy, like the above.
        "main_menu": SimpleLazyObject(_main_menu),
        "planner_short": SimpleLazyObject(_planner_short),
    }


def _main_menu():
    from core.nav_sample import get_menu

    return get_menu(planner_cta()["nav_url"])


def _planner_short():
    from core.nav_sample import planner_short

    return planner_short()
