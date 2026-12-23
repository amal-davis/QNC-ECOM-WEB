"""What the Home interior pages show (PRD pages 4 and 5, docs/DESIGN.md section 8.12).

SAMPLE PICTURES until the client sends photos: the project's own room renders, each with a
visible "Sample" label, and only while SHOW_SAMPLE_CONTENT is True. The wording is neutral: no
services, areas, prices, projects or timelines, because the client has not supplied any.
Process steps, details and videos are empty, so those sections are hidden, until then.

S2 replaces HUB and ROOMS with RoomPage and RoomPhoto (DATA_MODEL.md section 9), keeping the
keys the templates use.
"""

import re

from django.conf import settings
from django.urls import reverse

from core.home_sample import picture, showroom_image
from core.planner_cta import planner_cta

HUB = {
    "title": "Home interior",
    "intro": "Kitchens, bedrooms, dining and living rooms. Choose a room to start, or tell us "
    "about your home.",
    "picture": "slide-3.jpg",
    # The client's own steps, in order: [{"title": ..., "text": ...}].
    "process": [],
}

# key: the room in DATA_MODEL.md and in the planner's ?room= (INTEGRATION.md C8).
# slug: the page's address, /home-interior/<slug>/. The menu's list (core.nav_sample.ROOMS) has
# the same names and slugs.
ROOMS = [
    {
        "key": "kitchen",
        "slug": "kitchen",
        "name": "Kitchen",
        "noun": "a kitchen",
        "card": "Cabinets, worktops and room to cook.",
        "intro": "Start with your room size and how you cook. Look around, plan the space, then "
        "tell us what you need.",
        "picture": "slide-3.jpg",
        "card_picture": "kitchen.jpg",
        "photos": ["kitchen.jpg", "slide-3-tall.jpg"],
    },
    {
        "key": "bedroom",
        "slug": "bedroom",
        "name": "Bedroom",
        "noun": "a bedroom",
        "card": "Beds, wardrobes and a calm place to rest.",
        "intro": "Think about the bed, the wardrobe and the space between them. Look around, "
        "plan the space, then tell us what you need.",
        "picture": "bedroom.jpg",
        "card_picture": "bedroom.jpg",
        "photos": ["slide-2.jpg", "c_steel.jpg"],
    },
    {
        "key": "dining",
        "slug": "dining",
        "name": "Dining",
        "noun": "a dining room",
        "card": "A table that fits the room and the family.",
        "intro": "Count the chairs, then leave room to pull them out. Look around, plan the "
        "space, then tell us what you need.",
        "picture": "dining.jpg",
        "card_picture": "dining.jpg",
        "photos": ["c_wooden.jpg", "slide-3.jpg"],
    },
    {
        "key": "living",
        "slug": "living-room",
        "name": "Living room",
        "noun": "a living room",
        "card": "Sofas, tables and storage, arranged around you.",
        "intro": "Start with where everyone sits. Look around, plan the space, then tell us "
        "what you need.",
        "picture": "slide-1.jpg",
        "card_picture": "living.jpg",
        "photos": ["c_sofas.jpg", "living.jpg"],
    },
]


def room_by_slug(slug: str) -> dict | None:
    return next((room for room in ROOMS if room["slug"] == slug), None)


def room_url(room: dict) -> str:
    return reverse("content:home_interior_room", args=[room["slug"]])


def _sample(name: str, alt: str = "") -> dict | None:
    return picture(name, alt) if settings.SHOW_SAMPLE_CONTENT else None


def _card(room: dict) -> dict:
    return {
        "name": room["name"],
        "line": room["card"],
        "url": room_url(room),
        "image": _sample(room["card_picture"]),
    }


def _plan(room: str = "") -> dict:
    """The 3D section. Planner on: /planner/, with ?room= on a room page. Off: "Opening soon"
    and the enquiry form on the same page."""
    cta = planner_cta()
    if not cta["enabled"]:
        url = "#enquiry"
    else:
        url = f"{cta['button_url']}?room={room}" if room else cta["button_url"]
    return {**cta, "button_url": url}


def hub() -> dict:
    return {
        "title": HUB["title"],
        "intro": HUB["intro"],
        "image": _sample(HUB["picture"], "Sample picture of a kitchen and dining space"),
        "rooms": [_card(room) for room in ROOMS],
        "process": HUB["process"],
        "plan": _plan(),
        "plan_image": _sample("room-4.webp"),
        "showroom_image": showroom_image() if settings.SHOW_SAMPLE_CONTENT else None,
    }


def room_page(room: dict) -> dict:
    alt = f"Sample picture of {room['noun']}"
    names = room["photos"] if settings.SHOW_SAMPLE_CONTENT else []
    return {
        "title": room["name"],
        "intro": room["intro"],
        "image": _sample(room["picture"], alt),
        "photos": [
            picture(name, f"{alt}, {number} of {len(names)}")
            for number, name in enumerate(names, start=1)
        ],
        # The client's text and video link: hidden until supplied.
        "details": room.get("details", []),
        "video": video(room.get("video_url", "")),
        "plan": _plan(room["key"]),
        "plan_image": _sample("room-4.webp") if room["key"] == "living" else None,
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
