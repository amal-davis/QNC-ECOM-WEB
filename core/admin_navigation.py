"""The Unfold admin sidebar, built for each request (settings.UNFOLD["SIDEBAR"]["navigation"]).

Every model the user may see is placed in a group by its app. Groups with nothing the user may
see are hidden, so Store and Content appear once those apps have models (S2 and S3).
"3D Planner" is added only when PLANNER_ENABLED is True.
"""

from django.conf import settings
from django.contrib import admin

GROUPS = [
    ("Store", ["catalog", "cart", "orders", "payments"]),
    ("Content", ["content", "notifications"]),
    ("Customers", ["accounts"]),
    ("Settings", ["core", "auth", "django_celery_beat"]),
]
PLANNER_GROUP = ("3D Planner", ["planner"])


def navigation(request):
    groups = GROUPS + ([PLANNER_GROUP] if settings.PLANNER_ENABLED else [])
    # get_app_list() already leaves out anything the user has no permission for.
    apps = {app["app_label"]: app for app in admin.site.get_app_list(request)}
    return [
        {
            "title": title,
            "separator": True,
            "items": [
                {"title": model["name"], "link": model["admin_url"]}
                for label in labels
                if label in apps
                for model in apps[label]["models"]
                if model.get("admin_url")
            ],
        }
        for title, labels in groups
    ]
