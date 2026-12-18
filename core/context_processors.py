from django.conf import settings
from django.utils.functional import SimpleLazyObject

from core.models import SiteSettings


def site(request):
    return {
        # Loaded only if a template uses it.
        "site_settings": SimpleLazyObject(SiteSettings.load),
        "PLANNER_ENABLED": settings.PLANNER_ENABLED,
    }
