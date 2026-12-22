"""The one place that decides the "Plan your space in 3D" label, button and links.

Based only on settings.PLANNER_ENABLED (PRD section 3, rule 6):

- On:  the header and menu link and the home section's button go to /planner/.
- Off: the section stays on the home page with an "Opening soon" label. Its button goes to
       the Contact page, and the header and menu link go to the section (/#design-3d).
       Nothing links to /planner/.
- The product page's "Plan this in your room" link (product_label, product_url): to
  /planner/ when on; hidden when off (both blank).

/planner/ is a plain path, because planner URLs cannot be reversed while the planner is off.
Templates get the result as planner_cta from core.context_processors.site.
"""

from django.conf import settings
from django.urls import reverse

PLANNER_URL = "/planner/"
SECTION_ID = "design-3d"


def planner_cta(enabled: bool | None = None) -> dict:
    """enabled defaults to settings.PLANNER_ENABLED. /ui/ passes it to show both states."""
    if enabled is None:
        enabled = settings.PLANNER_ENABLED
    if enabled:
        return {
            "enabled": True,
            "nav_url": PLANNER_URL,
            "label": "",
            "button_label": "Start designing",
            "button_url": PLANNER_URL,
            "note": "",
            "product_label": "Plan this in your room",
            "product_url": PLANNER_URL,
        }
    return {
        "enabled": False,
        "nav_url": f"{reverse('home')}#{SECTION_ID}",
        "label": "Opening soon",
        "button_label": "Plan your room with us",
        "button_url": reverse("content:contact"),
        "note": "Until the planner opens, send us your room size and we will plan it with you.",
        "product_label": "",
        "product_url": "",
    }
