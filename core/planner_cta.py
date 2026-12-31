"""The one place that decides the "Plan your space in 3D" label, button and links.

Based only on settings.PLANNER_ENABLED (PRD section 3, rule 6):

- On:  the header and menu link and the home section's button go to /planner/.
- Off: the section stays on the home page with an "Opening soon" label. Its button goes to
       the Contact page, and the header and menu link go to the section (/#design-3d).
       Nothing links to /planner/.
- The 3D band on the Home interior pages and About uses the same, with a room (the planner's
  ?room=, INTEGRATION.md C8) and, while the planner is off, that page's own enquiry form in
  place of the Contact page.
- The product page's "Plan this in your room" link (product_label, product_url): to
  /planner/ when on; hidden when off (both blank).

/planner/ is a plain path, because planner URLs cannot be reversed while the planner is off.
Templates get the result as planner_cta from core.context_processors.site.
"""

from django.conf import settings
from django.urls import reverse

from core.home_pictures import ANY_ROOM

PLANNER_URL = "/planner/"
SECTION_ID = "design-3d"


def planner_url(room: str = ANY_ROOM) -> str:
    """The planner, opened on a room: "kitchen", "bedroom", "dining" or "living"."""
    return PLANNER_URL if room == ANY_ROOM else f"{PLANNER_URL}?room={room}"


def planner_cta(enabled: bool | None = None, room: str = ANY_ROOM, enquiry_url: str = "") -> dict:
    """enabled defaults to settings.PLANNER_ENABLED. /ui/ passes it to show both states.
    enquiry_url is where the button goes while the planner is off (default: Contact)."""
    if enabled is None:
        enabled = settings.PLANNER_ENABLED
    if enabled:
        return {
            "enabled": True,
            "nav_url": PLANNER_URL,
            "label": "",
            "button_label": "Start designing",
            "button_url": planner_url(room),
            "note": "",
            "product_label": "Plan this in your room",
            "product_url": PLANNER_URL,
        }
    return {
        "enabled": False,
        "nav_url": f"{reverse('home')}#{SECTION_ID}",
        "label": "Opening soon",
        "button_label": "Plan your room with us",
        "button_url": enquiry_url or reverse("content:contact"),
        "note": "Until the planner opens, send us your room size and we will plan it with you.",
        "product_label": "",
        "product_url": "",
    }
