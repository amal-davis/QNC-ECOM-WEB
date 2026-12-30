"""What the Home interior pages show (PRD pages 4 and 5, docs/DESIGN.md section 8.12).

The wording comes from the approved design (design/interiors-reference/); the lines for the
other three rooms follow the kitchen's. It claims no services, areas, prices, projects or
timelines, and the client still has to approve it. Process steps, details and videos are
empty, so those sections are hidden, until the client sends them.

SAMPLE PICTURES until the client sends photos: the project's own renders, labelled as samples,
and only while SHOW_SAMPLE_CONTENT is True. So is the sample estimate in the 3D band.

S2 replaces HUB and ROOMS with RoomPage and RoomPhoto (DATA_MODEL.md section 9), keeping the
keys the templates use.
"""

import re

from django.conf import settings
from django.urls import reverse

from core.home_sample import picture, planner_sample, showroom_image
from core.planner_cta import PLANNER_URL, planner_cta

HUB = {
    "title": "Home interior",
    "intro": "Kitchens, bedrooms, dining and living rooms. Tell us about your room",
    "intro_3d": ", or plan it yourself in 3D and see the estimate first",
    "enquiry_title": "Tell us about your room",
    "picture": "slide-3.jpg",
    "phone_picture": "slide-3-phone.jpg",
    "plan_title": "Plan your room in 3D before you visit",
    "plan_text": "Enter your room size, place furniture and choose finishes. You see the "
    "estimate with GST as you go, and can save the design to discuss with us.",
    # The client's own steps, in order: [{"title": ..., "text": ...}].
    "process": [],
}

# key: the room in DATA_MODEL.md and in the planner's ?room= (INTEGRATION.md C8).
# slug: the page's address, /home-interior/<slug>/. The menu's list (core.nav_sample.ROOMS) has
# the same names and slugs.
# noun: the room in a sentence ("Plan a dining room in 3D").
# place: what the planner puts in it ("place cabinets and worktops").
# photos: (sample picture, what it shows).
ROOMS = [
    {
        "key": "kitchen",
        "slug": "kitchen",
        "name": "Kitchen",
        "noun": "kitchen",
        "line": "Cabinets, worktops and storage, planned around the way you cook.",
        "place": "cabinets and worktops",
        "picture": "kitchen.jpg",
        "photos": [
            ("k-wide.jpg", "Kitchen with an island, wall cabinets and pendant lamps"),
            ("k-island.jpg", "Kitchen island with a white worktop"),
            ("k-cabinets.jpg", "Wooden wall cabinets above a tiled wall"),
            ("k-tall.jpg", "Tall blue unit beside the worktop"),
        ],
    },
    {
        "key": "bedroom",
        "slug": "bedroom",
        "name": "Bedroom",
        "noun": "bedroom",
        "line": "Beds, wardrobes and side tables that fit the room you have.",
        "place": "the bed, wardrobe and side tables",
        "picture": "bedroom.jpg",
        "photos": [
            ("slide-2.jpg", "Blue and white wardrobes, a chair and a footstool"),
            ("c_steel.jpg", "Two door blue wardrobe beside a white cabinet"),
        ],
    },
    {
        "key": "dining",
        "slug": "dining",
        "name": "Dining",
        "noun": "dining room",
        "line": "A table and chairs sized for your room and your family.",
        "place": "the table and chairs",
        "picture": "dining.jpg",
        "photos": [
            ("c_wooden.jpg", "Dark wooden table with four white chairs under an amber lamp"),
            ("k-dining.jpg", "Light wooden table with two blue chairs beside a plant"),
        ],
    },
    {
        "key": "living",
        "slug": "living-room",
        "name": "Living room",
        "noun": "living room",
        "line": "Sofas, storage and tables for the room everyone uses.",
        "place": "sofas, storage and tables",
        "picture": "living.jpg",
        "photos": [
            ("slide-1.jpg", "Living room with a cream sofa, an amber armchair and a sideboard"),
            ("c_sofas.jpg", "Blue three seater sofa with a round wooden table"),
        ],
    },
]


def room_by_slug(slug: str) -> dict | None:
    return next((room for room in ROOMS if room["slug"] == slug), None)


def room_url(room: dict) -> str:
    return reverse("content:home_interior_room", args=[room["slug"]])


def _sample(name: str, alt: str = "") -> dict | None:
    return picture(name, alt) if settings.SHOW_SAMPLE_CONTENT else None


def _planner_url(room: dict) -> str:
    return f"{PLANNER_URL}?room={room['key']}"


def _card(room: dict) -> dict:
    """A room on Home interior, in "Other rooms" and in the enquiry's tiles. "Plan a ... in 3D"
    opens the planner, or the "Opening soon" band on the same page while it is off."""
    return {
        "key": room["key"],
        "name": room["name"],
        "line": room["line"],
        "url": room_url(room),
        "image": _sample(room["picture"]),
        "ideas_label": f"See {room['name'].lower()} ideas",
        "plan_label": f"Plan a {room['noun']} in 3D",
        "plan_url": _planner_url(room) if planner_cta()["enabled"] else "#plan",
    }


def _plan(room: dict | None = None) -> dict:
    """The 3D band. Planner on: room buttons on Home interior, or one button on a room page.
    Off: "Opening soon", and the enquiry form on the same page."""
    cta = planner_cta()
    sample = planner_sample() if settings.SHOW_SAMPLE_CONTENT else None
    plan = {
        "enabled": cta["enabled"],
        "label": cta["label"],
        "title": f"Plan your {room['noun']} in 3D" if room else HUB["plan_title"],
        "text": cta["note"],
        "button_label": cta["button_label"],
        "button_url": "#enquiry",
        "rooms": [],
        "stages": [*sample["stages"], sample["image"]] if sample else [],
        "estimate": sample["estimate"] if sample else None,
    }
    if not cta["enabled"]:
        return plan
    if room:
        return plan | {
            "text": f"Enter the room size, place {room['place']}, and choose finishes. The "
            "estimate with GST updates as you go, and you can save the design to discuss with us.",
            "button_label": f"Start a {room['noun']} plan",
            "button_url": _planner_url(room),
        }
    return plan | {
        "text": HUB["plan_text"],
        "button_url": "",
        "rooms": [{"name": item["name"], "url": _planner_url(item)} for item in ROOMS],
    }


def hub_plan(enquiry_url: str) -> dict:
    """The Home interior page's 3D band for a page without the enquiry form (About): with the
    planner off, its button goes to the form at enquiry_url."""
    plan = _plan()
    return plan | {"button_url": enquiry_url} if plan["button_url"] else plan


def tiles() -> list[dict]:
    return [_card(room) for room in ROOMS]


def hub() -> dict:
    image = _sample(HUB["picture"])
    if image:
        image["phone"] = picture(HUB["phone_picture"])
    planner_on = planner_cta()["enabled"]
    return {
        "title": HUB["title"],
        "intro": HUB["intro"] + (HUB["intro_3d"] if planner_on else "") + ".",
        "image": image,
        "rooms": tiles(),
        "process": HUB["process"],
        "plan": _plan(),
        "enquiry_title": HUB["enquiry_title"],
        "tiles": tiles(),
        "showroom_image": showroom_image() if settings.SHOW_SAMPLE_CONTENT else None,
    }


def room_page(room: dict) -> dict:
    noun = room["noun"]
    ask = f" Tell us about your {noun}"
    if planner_cta()["enabled"]:
        ask += ", or plan it in 3D first"
    photos = room["photos"] if settings.SHOW_SAMPLE_CONTENT else []
    return {
        "title": room["name"],
        "name": room["name"],  # the picture viewer's label
        "intro": f"{room['line']}{ask}.",
        "image": _sample(room["picture"]),
        "plan_label": f"Plan a {noun} in 3D",
        "photos_title": f"{noun.capitalize()} pictures",
        "photos_note": "Sample pictures until QNC's own projects are added." if photos else "",
        "photos": [picture(name, alt) for name, alt in photos],
        # The client's text and video link: hidden until supplied.
        "details_title": f"About QNC {noun}s",
        "details": room.get("details", []),
        "video": video(room.get("video_url", "")),
        "plan": _plan(room),
        "enquiry_title": f"Ask about your {noun}",
        "tiles": tiles(),
        "others": [_card(other) for other in ROOMS if other is not room],
    }


VIDEO_PATTERNS = [
    (
        r"https://(?:www\.)?youtube\.com/watch\?v=([\w-]{11})(?:&.*)?",
        "https://www.youtube-nocookie.com/embed/{}?autoplay=1",
    ),
    (
        r"https://youtu\.be/([\w-]{11})(?:\?.*)?",
        "https://www.youtube-nocookie.com/embed/{}?autoplay=1",
    ),
    (
        r"https://(?:www\.)?vimeo\.com/(\d+)(?:\?.*)?",
        "https://player.vimeo.com/video/{}?autoplay=1",
    ),
]


def video(url: str) -> dict | None:
    """A YouTube or Vimeo link and its player address (PRD CON-03: loaded only when tapped).
    Any other address is ignored."""
    for pattern, player in VIDEO_PATTERNS:
        if found := re.fullmatch(pattern, url or ""):
            return {"url": url, "embed": player.format(found.group(1))}
    return None
