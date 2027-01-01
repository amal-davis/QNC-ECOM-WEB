"""The home page's picture slots: every picture on the page has a name here, and nothing else
decides which file shows (docs/DESIGN.md section 8.2). So do the pictures of the 3D scene, which
the Home interior pages and About show too (core/plan_scene.py).

SLOTS says what each place needs: its shape and smallest size on desktop, and on phones when
that differs. static/images/home/manifest.json says what is in it now. scripts/home_pictures.py
writes both the files and the manifest: to replace a picture, put the new one in home-pictures/
under the slot's name and run the script. No code changes.

Each picture in the manifest has a source:

  "qnc"     QNC's own photo. Shows everywhere, production included.
  "sample"  Anything else: our renders, or stand-ins. Shows only while SHOW_SAMPLE_CONTENT is
            True, with the "Sample picture" tag. picture() gives None on production, and the
            page then shows a plain night block.

"treated" marks our own bright renders, which home-night.css makes darker and warmer. Pictures
added with the script are shown as they are. "credit" says where a picture came from (source,
photographer, licence, date added); the script writes CREDITS.md from it.

S2 replaces the manifest with rows that staff manage in the admin (PRD CON-01), returning the
same keys.
"""

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from django.templatetags.static import static

FOLDER = "images/home/"
DIRECTORY = Path(settings.BASE_DIR) / "static" / "images" / "home"
MANIFEST = DIRECTORY / "manifest.json"

# Up to 900 px the page uses the phone picture, where a slot has one.
PHONE_MEDIA = "(max-width: 56.25em)"
DESKTOP_MEDIA = "(min-width: 56.3125em)"
# The banner slider's tall phone pictures: up to 599 px. Tablets use the wide ones.
TALL_MEDIA = ("(max-width: 37.4375em)", "(min-width: 37.5em)")


@dataclass(frozen=True)
class Crop:
    """One shape of a slot: the smallest original to ask for, the widths made from it, the
    largest AVIF file allowed at the largest width, and how wide it is shown."""

    size: tuple[int, int]
    widths: tuple[int, ...]
    limit_kb: int
    sizes: str


@dataclass(frozen=True)
class Slot:
    what: str  # for launch_check and QNC
    desktop: Crop
    phone: Crop | None = None
    media: tuple[str, str] = (PHONE_MEDIA, DESKTOP_MEDIA)  # when each of the two is used
    clear: bool = False  # a cut-out: its clear background is kept
    needed: bool = True  # False: launch_check only warns, because the page is complete without it
    room: str = ""  # a room page's own 3D scene ("kitchen"): not on the home page


def _hero(what):
    return Slot(
        what,
        # Each panel is half the screen, or 55% while it is wider (home-night.css).
        Crop((2000, 2000), (720, 1080, 1440, 2000), 220, "55vw"),
        # Taller than the screen is wide, so the picture is drawn wider than the screen.
        Crop((1200, 1500), (480, 800, 1200), 100, "(max-width: 43.6875em) 120vw, 75vw"),
    )


TILE = Crop((1000, 1500), (360, 540, 800, 1000), 70, "")


def _tile(what, across, phone=None):
    """across: how many tiles share the row on desktop."""
    sizes = f"(max-width: 56.25em) 50vw, (max-width: 90em) {100 // across}vw, {1312 // across}px"
    return Slot(what, Crop(TILE.size, TILE.widths, TILE.limit_kb, sizes), phone)


def _slide(what):
    return Slot(
        what,
        # On tablets the slide is 560 px high, so the wide picture is drawn 996 px wide.
        Crop((2560, 1440), (1280, 1920, 2560), 240, "(max-width: 62.25em) 996px, 100vw"),
        # The slide is up to 780 px high, so the tall picture is drawn up to 439 px wide.
        Crop((1080, 1920), (480, 800, 1080), 100, "max(100vw, 439px)"),
        TALL_MEDIA,
    )


ANY_ROOM = "any"  # the general 3D scene
GENERAL_ROOM = "living"  # the room that the general scene shows: its page uses it as its own
SCENE_ROOMS = {"kitchen": "Kitchen", "bedroom": "Bedroom", "dining": "Dining", "living": "Living"}
SCENE_STEPS = ("the empty room", "the first furniture", "more furniture", "the finished room")


def scene_slots(room: str) -> list[str]:
    """The four slots of the general 3D scene ("any") or of a room's own."""
    prefix = "3d" if room == ANY_ROOM else f"3d-{room}"
    return [f"{prefix}-step-{number}" for number in (1, 2, 3, 4)]


def _scene(room=ANY_ROOM):
    """The four layers of one 3D scene. They are shown over each other, so all four have the same
    framing. With --real they come from the real planner. A room's own slots stay empty until all
    four of its pictures are in (core/plan_scene.py)."""
    name = f"{SCENE_ROOMS[room]} 3D scene" if room != ANY_ROOM else "3D scene"
    sizes = "(max-width: 56.25em) min(100vw, 640px), (max-width: 90em) 52vw, 750px"
    # 1200: a 390 px phone at 3x needs 1170, and would otherwise take the largest file.
    crop = Crop((1400, 1200), (600, 1000, 1200, 1400), 45, sizes)
    own = "" if room == ANY_ROOM else room
    return {
        slot: Slot(f"{name}, step {n}, {step}", crop, clear=True, needed=False, room=own)
        for n, (slot, step) in enumerate(zip(scene_slots(room), SCENE_STEPS, strict=True), 1)
    }


SLOTS = {
    "slide-1": _slide("banner slide 1, the whole home"),
    "slide-2": _slide("banner slide 2, steel almirahs"),
    "slide-3": _slide("banner slide 3, a kitchen"),
    "hero-interiors": _hero("choose your path, Home interiors"),
    "hero-shop": _hero("choose your path, Shop furniture"),
    "tile-kitchen": _tile("interiors, Kitchen", 4),
    "tile-bedroom": _tile("interiors, Bedroom", 4),
    "tile-dining": _tile("interiors, Dining", 4),
    "tile-living": _tile("interiors, Living room", 4),
    **_scene(),
    "tile-steel": _tile("shop by range, Steel furniture", 5),
    "tile-wooden": _tile("shop by range, Wooden furniture", 5),
    "tile-sofas": _tile("shop by range, Sofas", 5),
    "tile-kids": _tile("shop by range, Kids", 5),
    # On phones the fifth tile is wide, across both columns.
    "tile-accessories": _tile(
        "shop by range, Accessories", 5, Crop((1200, 900), (480, 800, 1200), 70, "100vw")
    ),
    "band-showroom": Slot(
        "the showroom",
        Crop((2560, 1440), (1280, 1920, 2560), 240, "100vw"),
        Crop((1200, 1500), (480, 800, 1200), 70, "100vw"),
    ),
    **{slot: found for room in SCENE_ROOMS for slot, found in _scene(room).items()},
}


def file_name(slot: str, crop: str, width: int, extension: str) -> str:
    return f"{slot}-{crop}-{width}.{extension}"


@lru_cache(maxsize=1)
def _read(changed: int) -> dict:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def manifest() -> dict:
    """{slot: {"source", "treated", "crops": {"desktop": {"width", "height", "widths"}, ...}}}.
    Read again when the script has changed it, so a running dev server shows new pictures."""
    return _read(MANIFEST.stat().st_mtime_ns)


def is_real(slot: str) -> bool:
    """True once the slot holds QNC's own photo."""
    return manifest().get(slot, {}).get("source") == "qnc"


def sample_source(slot: str) -> str | None:
    """Where the sample picture in the slot came from, for launch_check. None when there is no
    sample in it."""
    row = manifest().get(slot)
    if not row or row["source"] == "qnc":
        return None
    credit = row.get("credit", {})
    if not credit.get("source"):
        return "NO SOURCE RECORDED"
    return ", ".join(part for part in (credit["source"], credit.get("by")) if part)


def _srcset(slot, crop, widths, extension):
    return ", ".join(f"{static(FOLDER + file_name(slot, crop, w, extension))} {w}w" for w in widths)


def picture(slot: str) -> dict | None:
    """What templates/home/_picture.html shows, or None for a plain block: an empty slot, or a
    sample while SHOW_SAMPLE_CONTENT is False."""
    row = manifest().get(slot)
    if not row or (row["source"] != "qnc" and not settings.SHOW_SAMPLE_CONTENT):
        return None
    found = {"slot": slot, "sample": row["source"] != "qnc", "treated": row["treated"]}
    for name, made in row["crops"].items():
        crop = getattr(SLOTS[slot], name)
        found[name] = {
            "width": made["width"],
            "height": made["height"],
            "sizes": crop.sizes,
            "avif": _srcset(slot, name, made["widths"], "avif"),
            "webp": _srcset(slot, name, made["widths"], "webp"),
            "url": static(FOLDER + file_name(slot, name, made["widths"][-1], "webp")),
            "media": SLOTS[slot].media[0 if name == "phone" else 1],
        }
    return found
