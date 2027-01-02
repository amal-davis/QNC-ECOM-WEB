from functools import partial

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
        # The header's mega menu and drawer, and the footer's shop links: from core.nav_sample or
        # the database (CATALOGUE_SOURCE). Lazy, like the above.
        "main_menu": SimpleLazyObject(_main_menu),
        "planner_short": SimpleLazyObject(_planner_short),
        # The policy pages' links, blank while a page is closed (core.policies). Lazy too.
        "policies": SimpleLazyObject(_policies),
        # The About page's link, blank while the page is closed (content.about).
        "about_url": SimpleLazyObject(_about_url),
        # The header's cart count, from the session cart (cart.session_cart). A callable, so
        # the template reads it only where the header is shown.
        "cart_count": partial(_cart_count, request),
    }


def _policies():
    from core.policies import links

    return links()


def _about_url():
    from content.about import url

    return url()


def _cart_count(request):
    from cart.session_cart import count

    return count(getattr(request, "session", None))


def _main_menu():
    from core.nav_sample import get_menu

    tops = None
    if settings.CATALOGUE_SOURCE == "database":
        from catalog.database import DatabaseShop

        tops = DatabaseShop().menu_tops()
    return get_menu(planner_cta()["nav_url"], tops)


def _planner_short():
    from core.nav_sample import planner_short

    return planner_short()
