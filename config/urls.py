from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from core import views

urlpatterns = [
    path("", views.home, name="home"),
    path("healthz/", views.healthz, name="healthz"),
    path(settings.ADMIN_URL, admin.site.urls),
]

# The planner gate (INTEGRATION.md section 4 and C10). With PLANNER_ENABLED False, both
# prefixes return 404 and the planner package is never imported.
if settings.PLANNER_ENABLED:
    urlpatterns += [
        path("planner/", include("planner.urls", namespace="planner")),
        path("api/planner/", include("planner.api_urls", namespace="planner_api")),
    ]

# Public uploads in local development only. static() adds nothing unless DEBUG is True.
# The private folder is never served.
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
