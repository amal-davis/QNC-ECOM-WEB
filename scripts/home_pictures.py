r"""Put new pictures on the home page, without changing any code.

1. Save each picture in the folder home-pictures/ (in the project; Git ignores it), named after
   its slot:

       hero-shop.jpg            one picture for desktop and phones (each is cut from it)
       hero-shop-desktop.jpg    or one for each
       hero-shop-phone.jpg

   JPG, PNG, WebP, AVIF and TIFF work. The slots and sizes are in core/home_pictures.py; this
   prints them:

       .venv\Scripts\python scripts\home_pictures.py --list

2. Run it. Every picture in the folder is used:

       .venv\Scripts\python scripts\home_pictures.py

   Or only some slots, by name:

       .venv\Scripts\python scripts\home_pictures.py hero-shop

   For QNC's own photos, add --real. Without it a picture counts as a sample: it carries the
   "Sample picture" tag and never shows on production. Use --real only for real photos of QNC's
   own products, projects or showroom.

It cuts each picture to the slot's shape, saves it as AVIF and WebP in several widths in
static/images/home/, and updates manifest.json there. The cut is made round the middle; to keep
another part, give the point to keep, in percent from the left and top, for one slot:

       .venv\Scripts\python scripts\home_pictures.py hero-shop --focus 70,50

The banner slider's pictures (slide-1, slide-2, slide-3) have the words over them. The phone
picture is tall (9:16, at least 1080 x 1920) and needs a calm top half, such as plain wall, with
the furniture in the lower half. The desktop picture needs a calm left side.

The 3D scene's four pictures (3d-step-1 to 3d-step-4) are layers: the same room from the same
place, empty at step 1 and finished at step 4. Save them as transparent WebP or PNG, 1400 x 1200,
all four with the same framing. For pictures from the real planner, add --real.

The four room pages of Home interior can have a 3D scene of their own: 3d-kitchen-step-1 to
3d-kitchen-step-4, and the same for bedroom, dining and living. A room's four are used once all
four are in; until then its page shows the general ones. --samples does not work for them.

Say where each picture came from, for one slot at a time:

       .venv\Scripts\python scripts\home_pictures.py hero-shop --source "https://..." --by "Name"

   --source is the photo's page (not the picture file) and --by the photographer. The licence
   name is filled in for Unsplash, Pexels and Pixabay; for any other site add --licence "...".
   For a render that Softverses made, give "Own render" in place of the page:

       .venv\Scripts\python scripts\home_pictures.py SLOT --source "Own render" --by "Softverses"

   Its licence is then "Own work"; with someone else's 3D model in it, name the model and its
   licence too, with --licence.
   They are kept in manifest.json, and CREDITS.md is written from it: don't edit CREDITS.md. A
   later run with the same picture keeps its credit; a different picture starts with none. A
   sample with no source gets a warning here and in launch_check.

It says when a picture is smaller than the slot asks for, and works out the page's weight. Then
refresh the home page, look, and commit static/images/home/.

--samples puts our own renders back (all the slots still on a treated render, or the ones
named). It never touches QNC's photos unless they are named.
"""

import argparse
import hashlib
import io
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image, ImageCms, ImageOps

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

from core.home_pictures import (  # noqa: E402
    DIRECTORY,
    MANIFEST,
    SLOTS,
    file_name,
)

INBOX = BASE_DIR / "home-pictures"
SAMPLE = BASE_DIR / "static" / "images" / "sample"
EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp", ".avif", ".tif", ".tiff")
NIGHT = "#0B1520"

# Our renders, and the part of each to use: (picture, left, top, right, bottom).
RENDERS = {
    "slide-1": {
        "desktop": ("slide-1.jpg", 333, 0, 2200, 1050),
        "phone": ("slide-1-tall.jpg", 0, 0, 900, 1600),
    },
    "slide-2": {
        "desktop": ("slide-2.jpg", 333, 0, 2200, 1050),
        "phone": ("slide-2-tall.jpg", 0, 0, 900, 1600),
    },
    "slide-3": {
        "desktop": ("slide-3.jpg", 333, 0, 2200, 1050),
        "phone": ("slide-3-tall.jpg", 0, 0, 900, 1600),
    },
    "hero-interiors": {
        "desktop": ("slide-3.jpg", 850, 0, 2200, 1050),
        "phone": ("slide-3-tall.jpg", 0, 700, 900, 1600),
    },
    "hero-shop": {
        "desktop": ("slide-1.jpg", 650, 0, 2000, 1050),
        "phone": ("slide-1-tall.jpg", 0, 700, 900, 1600),
    },
    "tile-kitchen": {"desktop": ("kitchen.jpg", 280, 0, 947, 1000)},
    "tile-bedroom": {"desktop": ("bedroom.jpg", 365, 0, 1032, 1000)},
    "tile-dining": {"desktop": ("dining.jpg", 283, 0, 950, 1000)},
    "tile-living": {"desktop": ("living.jpg", 500, 0, 1060, 840)},
    # The almirah in the showroom render: c_steel.jpg has a large amber wall.
    "tile-steel": {"desktop": ("showroom.jpg", 1340, 150, 1940, 1050)},
    "tile-wooden": {"desktop": ("c_wooden.jpg", 300, 0, 847, 820)},
    "tile-sofas": {"desktop": ("c_sofas.jpg", 265, 0, 998, 1100)},
    "tile-kids": {"desktop": ("c_kids.jpg", 235, 0, 782, 820)},
    "tile-accessories": {
        "desktop": ("c_acc.jpg", 370, 0, 917, 820),
        "phone": ("c_acc.jpg", 0, 0, 1093, 820),
    },
    "band-showroom": {
        "desktop": ("showroom.jpg", 0, 0, 2000, 1125),
        "phone": ("showroom.jpg", 130, 0, 1050, 1150),
    },
}


def with_floor(picture: Image.Image, shape: tuple[int, int]) -> Image.Image:
    """The words of the two paths stand on the lowest part, where our renders have the
    furniture. This carries the floor on below the render, fading to night, up to the shape."""
    height = round(picture.width * shape[1] / shape[0])
    extra = height - picture.height
    floor = picture.crop((0, picture.height - 6, picture.width, picture.height))
    floor = floor.resize((picture.width, extra), Image.Resampling.BICUBIC)
    fade = Image.linear_gradient("L").resize((picture.width, extra))
    floor.paste(Image.new("RGB", floor.size, NIGHT), (0, 0), fade)
    whole = Image.new("RGB", (picture.width, height), NIGHT)
    whole.paste(picture, (0, 0))
    whole.paste(floor, (0, picture.height))
    return whole


def render(slot: str, crop: str) -> Image.Image:
    if SLOTS[slot].clear:  # 3d-step-N: the same room at each step, already cut out
        with Image.open(SAMPLE / f"room-{slot[-1]}.webp") as room:
            return room.convert("RGBA")
    name, *box = RENDERS[slot][crop]
    with Image.open(SAMPLE / name) as picture:
        part = picture.convert("RGB").crop(box)
    if slot.startswith("hero-"):
        part = with_floor(part, getattr(SLOTS[slot], crop).size)
    return part


def open_picture(path: Path, clear=False) -> Image.Image:
    """Upright, in sRGB, and without its hidden details (a phone writes the place and time into
    a photo). Clear parts are kept for a slot that needs them, and are otherwise filled with the
    night colour."""
    with Image.open(path) as source:
        picture = ImageOps.exif_transpose(source)
        profile = picture.info.get("icc_profile")
        if profile and picture.mode in ("RGB", "CMYK"):
            try:
                picture = ImageCms.profileToProfile(
                    picture, io.BytesIO(profile), ImageCms.createProfile("sRGB"), outputMode="RGB"
                )
            except ImageCms.PyCMSError:
                print(f"  {path.name}: its colour profile can't be read; colours may differ")
        if clear:
            cut_out = Image.new("RGBA", picture.size)
            cut_out.paste(picture.convert("RGBA"))
            return cut_out
        if picture.mode in ("RGBA", "LA", "P"):
            picture = picture.convert("RGBA")
            ground = Image.new("RGBA", picture.size, NIGHT)
            ground.alpha_composite(picture)
            picture = ground
        clean = Image.new("RGB", picture.size)
        clean.paste(picture.convert("RGB"))
        return clean


def cut(picture: Image.Image, shape: tuple[int, int], focus=(50, 50)) -> Image.Image:
    """The largest part with this shape, as near as it can be to the focus point."""
    ratio = shape[0] / shape[1]
    width, height = picture.size
    if width / height > ratio:
        width = round(height * ratio)
    else:
        height = round(width / ratio)
    left = round(picture.width * focus[0] / 100 - width / 2)
    top = round(picture.height * focus[1] / 100 - height / 2)
    left = max(0, min(left, picture.width - width))
    top = max(0, min(top, picture.height - height))
    return picture.crop((left, top, left + width, top + height))


def widths_for(crop, width: int) -> list[int]:
    """The slot's widths that this picture is large enough for; never enlarged."""
    fits = [w for w in crop.widths if w <= width]
    return fits if fits and fits[-1] == crop.widths[-1] else [*fits, width]


def encode(picture: Image.Image, extension: str, limit: float, speed: int = 6) -> bytes:
    """As good as fits in limit bytes; the last try is kept whatever its size. speed: AVIF's;
    3 is much slower than 6, but keeps fine detail, such as floor boards, in a smaller file."""
    qualities = (60, 54, 48, 42, 36, 30) if extension == "avif" else (78, 72, 64, 56, 48, 40)
    for quality in qualities:
        out = io.BytesIO()
        options = {"speed": speed} if extension == "avif" else {"method": 5}
        picture.save(out, extension.upper(), quality=quality, **options)
        if out.tell() <= limit:
            break
    return out.getvalue()


def make(slot: str, name: str, picture: Image.Image) -> tuple[dict, dict[str, bytes]]:
    """The manifest entry and the files of one crop. Nothing is written yet."""
    crop = getattr(SLOTS[slot], name)
    entry = {"width": picture.width, "height": picture.height}
    entry["widths"] = widths_for(crop, picture.width)
    speed = 3 if SLOTS[slot].clear else 6  # the 3D scene: four pictures on one page
    jobs = {}
    for width in entry["widths"]:
        small = picture.resize(
            (width, round(width * picture.height / picture.width)), Image.Resampling.LANCZOS
        )
        # A smaller file may use a little more of its share than the largest one.
        limit = crop.limit_kb * 1000 * min(1, width / crop.widths[-1]) ** 1.6
        jobs[file_name(slot, name, width, "avif")] = (small, "avif", limit, speed)
        # A copy: Pillow keeps the save options on the picture, and these run at the same time.
        jobs[file_name(slot, name, width, "webp")] = (small.copy(), "webp", limit * 1.3)
    with ThreadPoolExecutor(4) as pool:
        made = pool.map(lambda job: encode(*job), jobs.values())
        return entry, dict(zip(jobs, made, strict=True))


def read_manifest() -> dict:
    return json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}


# The licence of every free photo on these sites.
LICENCES = {
    "unsplash.com": "Unsplash License",
    "pexels.com": "Pexels License",
    "pixabay.com": "Pixabay Content License",
}

# --source for a render that Softverses made and put in home-pictures/, which has no page.
OWN_RENDER = "Own render"

OUR_RENDER = {
    "source": "Our own render",
    "by": "Made for this website",
    "licence": "Own work, with 3D models under CC BY 4.0 (see below)",
}

CREDITS_HEAD = """# Where the home page's pictures come from

Written by scripts/home_pictures.py from manifest.json. Don't edit it: run the script with
--source and --by.

| Slot | Picture | Source | Photographer | Licence | Added |
|---|---|---|---|---|---|
"""

CREDITS_FOOT = """
"Our own render" is a crop of a picture in ../sample/, and ../sample/CREDITS.txt applies to it.
Those renders include 3D models by Wayfair, LLC and Darmstadt Graphics Group GmbH under
CC BY 4.0, with colours changed.

"Own render" is a picture that its maker rendered for this website.

CC BY 4.0: https://creativecommons.org/licenses/by/4.0/
"""


def photo_page(text: str) -> str:
    text = text.strip()
    if text == OWN_RENDER:
        return text
    parts = urlsplit(text)
    if parts.scheme not in ("http", "https") or not parts.hostname or " " in text:
        raise argparse.ArgumentTypeError(
            f'give the photo page\'s full address, https://..., or "{OWN_RENDER}"'
        )
    return text


def licence_for(source: str) -> str:
    if source == OWN_RENDER:
        return "Own work"
    host = urlsplit(source).hostname or ""
    for site, licence in LICENCES.items():
        if host == site or host.endswith("." + site):
            return licence
    return ""


def fingerprint(files: dict[str, Path]) -> str:
    """The same for the same original pictures, whatever the cut."""
    parts = (hashlib.sha256(files[name].read_bytes()).hexdigest() for name in sorted(files))
    return hashlib.sha256("".join(parts).encode()).hexdigest()[:16]


def credit_for(slot: str, files: dict[str, Path], source="", by="", licence="") -> dict:
    """The slot's credit: what is given now, over what is known about the same picture."""
    original = fingerprint(files)
    known = read_manifest().get(slot, {}).get("credit", {})
    if known.get("original") != original:
        known = {}
    if source and source != known.get("source"):
        known = {"added": known.get("added")}  # another photo page: its own name and licence
    source = source or known.get("source", "")
    return {
        "source": source,
        "by": by.strip() or known.get("by", ""),
        "licence": licence.strip() or known.get("licence") or licence_for(source),
        "added": known.get("added") or date.today().isoformat(),
        "original": original,
    }


def write_credits() -> None:
    def cell(text):
        return " ".join(text.split()).replace("|", "\\|") or "Not given"

    lines = []
    for slot, row in read_manifest().items():
        credit = row.get("credit", {})
        kind = "QNC's own" if row["source"] == "qnc" else "Sample"
        values = [credit.get(key, "") for key in ("source", "by", "licence", "added")]
        lines.append("| " + " | ".join([slot, kind, *map(cell, values)]) + " |\n")
    text = CREDITS_HEAD + "".join(lines) + CREDITS_FOOT
    (DIRECTORY / "CREDITS.md").write_text(text, encoding="utf-8", newline="\n")


def warn_about_credits() -> None:
    for slot, row in read_manifest().items():
        if row["source"] == "qnc":
            continue
        credit = row.get("credit", {})
        if not credit.get("source"):
            print(f"  WARNING  {slot}: a sample picture with no source. Add it with")
            print(f'           {slot} --source "https://..." --by "Name"')
        elif not credit.get("licence"):
            print(f"  WARNING  {slot}: no licence name for this site. Add it with")
            print(f'           {slot} --licence "..."')


def save(slot: str, source: str, treated: bool, made: dict, credit: dict) -> None:
    """Write the slot's new files, then the manifest and CREDITS.md, then remove the slot's
    files that the manifest no longer names."""
    crops, files = {}, {}
    for name, (entry, crop_files) in made.items():
        crops[name] = entry
        files |= crop_files
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (DIRECTORY / name).write_bytes(data)
    rows = read_manifest()
    rows[slot] = {"source": source, "treated": treated, "credit": credit, "crops": crops}
    rows = {key: rows[key] for key in SLOTS if key in rows}
    new = MANIFEST.with_suffix(".new")
    new.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8", newline="\n")
    new.replace(MANIFEST)
    write_credits()
    for crop in ("desktop", "phone"):
        for extension in ("avif", "webp"):
            for old in DIRECTORY.glob(f"{slot}-{crop}-*.{extension}"):
                if old.name not in files:
                    old.unlink()


def crops_of(slot: str) -> list[str]:
    return ["desktop", "phone"] if SLOTS[slot].phone else ["desktop"]


def inbox(folder: Path) -> tuple[dict[str, dict[str, Path]], list[str]]:
    """{slot: {crop: file}} for the pictures in the folder, and what is wrong with the others."""
    found, problems = {}, []
    names = {slot: (slot, "both") for slot in SLOTS}
    names |= {f"{slot}-{crop}": (slot, crop) for slot in SLOTS for crop in ("desktop", "phone")}
    for path in sorted(folder.iterdir()):
        if path.is_dir() or path.name.startswith("."):
            continue
        slot, crop = names.get(path.stem.lower(), (None, None))
        if not slot:
            problems.append(f"{path.name}: no slot has this name (see --list)")
        elif path.suffix.lower() not in EXTENSIONS:
            problems.append(f"{path.name}: not a picture type this can read")
        elif crop == "phone" and not SLOTS[slot].phone:
            problems.append(f"{path.name}: this slot has one picture for all screens: {slot}.jpg")
        elif crop in found.setdefault(slot, {}):
            problems.append(f"{path.name}: {found[slot][crop].name} is for the same place")
        else:
            found[slot][crop] = path
    return {slot: files for slot, files in found.items() if files}, problems


def replace(slot: str, files: dict[str, Path], focus) -> dict:
    """Cut and encode the slot's pictures. A shape with no picture of its own is cut from the
    slot's one picture, or from the other shape's."""
    made = {}
    for name in crops_of(slot):
        path = files.get(name) or files.get("both") or next(iter(files.values()))
        clear = SLOTS[slot].clear
        picture = cut(open_picture(path, clear), getattr(SLOTS[slot], name).size, focus)
        wanted = getattr(SLOTS[slot], name).size
        note = ""
        if picture.width < wanted[0]:
            note = f"  SMALL: {wanted[0]} x {wanted[1]} or more is sharper"
        if name not in files and "both" not in files:
            note += f"  (no {name} picture, so cut from {path.name})"
        if clear and picture.getchannel("A").getextrema()[0] == 255:
            note += "  NO CLEAR BACKGROUND: it hides the night colour behind the room"
        print(f"  {slot} {name}: {path.name}, {picture.width} x {picture.height}{note}")
        made[name] = make(slot, name, picture)
    return made


def pick(widths: list[int], needed: float) -> int:
    """The width a browser takes from a srcset."""
    return next((w for w in widths if w >= needed), widths[-1])


# How wide each picture is drawn, as a share of the screen: (phone 390 px, desktop 1440 px).
SHOWN = {
    "slide": (1.13, 1),
    "hero": (1.2, 0.55),
    "band": (1, 1),
    "tile": (0.5, 0.25),
    "3d": (1, 0.52),
}
LIMIT_KB = {"phone": 700, "desktop": 900, "first": 120}
PRODUCTS_KB = {"phone": 60, "desktop": 60}  # the four product cards, at most


def weight() -> dict[str, float]:
    """KB of the home page's own pictures after a full scroll: a phone (390 px, 3x) and a desktop
    (1440 px), with the product cards, and the first picture alone on a phone."""
    totals = {"phone": 0.0, "desktop": 0.0, "first": 0.0}
    for slot, row in read_manifest().items():
        if SLOTS[slot].room:
            continue  # shown on a room page
        shares = SHOWN[slot.split("-")[0]]
        for screen, pixels, share in (
            ("phone", 390 * 3, shares[0]),
            ("desktop", 1440, shares[1]),
        ):
            crop = screen if screen in row["crops"] else "desktop"
            if slot == "tile-accessories" and screen == "phone":
                share = 1
            width = pick(row["crops"][crop]["widths"], pixels * share)
            size = (DIRECTORY / file_name(slot, crop, width, "avif")).stat().st_size / 1000
            totals[screen] += size
            # The first slide, or the first path when the slider is hidden (production).
            if slot in ("slide-1", "hero-interiors") and screen == "phone":
                totals["first"] = max(totals["first"], size)
    for screen, extra in PRODUCTS_KB.items():
        totals[screen] += extra
    return totals


def report_weight() -> bool:
    ok = True
    print("\nThe page's pictures (AVIF, whole page):")
    for name, size in weight().items():
        label = {"phone": "phone", "desktop": "desktop", "first": "first picture, phone"}[name]
        over = size > LIMIT_KB[name]
        ok = ok and not over
        note = "  OVER THE LIMIT" if over else ""
        print(f"  {label}: {size:.0f} KB of {LIMIT_KB[name]} KB{note}")
    return ok


def show_list() -> None:
    rows = read_manifest()
    print("Slide pictures need a calm area for the words: the top on phones, the left on desktop.")
    print("The four pictures of a 3D scene need a clear background and the same framing.")
    print(f"{'Slot':<20}{'Desktop, at least':<20}{'Phone, at least':<18}Now")
    for name, slot in SLOTS.items():
        desktop = "{} x {}".format(*slot.desktop.size)
        phone = "{} x {}".format(*slot.phone.size) if slot.phone else "the same"
        now = {"qnc": "QNC's photo", "sample": "sample"}.get(rows.get(name, {}).get("source"), "-")
        if rows.get(name, {}).get("treated"):
            now += " (our render)"
        print(f"{name:<20}{desktop:<20}{phone:<18}{now}")


def focus_point(text: str) -> tuple[float, float]:
    try:
        x, y = (float(part) for part in text.split(","))
    except ValueError:
        raise argparse.ArgumentTypeError("give two numbers, such as 70,50") from None
    if not (0 <= x <= 100 and 0 <= y <= 100):
        raise argparse.ArgumentTypeError("each number is from 0 to 100")
    return x, y


def main(arguments=None) -> int:
    parser = argparse.ArgumentParser(
        description="Put new pictures on the home page.",
        epilog="Phone pictures for slide-1, slide-2 and slide-3 are tall (9:16, at least "
        "1080 x 1920) and need a calm top area, because the words go there.",
    )
    parser.add_argument("slots", nargs="*", help="only these slots (default: all in the folder)")
    parser.add_argument("--real", action="store_true", help="QNC's own photos")
    parser.add_argument("--focus", type=focus_point, help="the point to keep, such as 70,50")
    parser.add_argument("--source", type=photo_page, help=f'the photo\'s page, or "{OWN_RENDER}"')
    parser.add_argument("--by", default="", help="the photographer")
    parser.add_argument("--licence", default="", help="the licence, for a site not known here")
    parser.add_argument("--samples", action="store_true", help="put our own renders back")
    parser.add_argument("--list", action="store_true", help="the slots, sizes and what is in them")
    options = parser.parse_args(arguments)
    unknown = [name for name in options.slots if name not in SLOTS]
    if unknown:
        parser.error(f"no such slot: {', '.join(unknown)} (see --list)")
    if options.samples and any(SLOTS[name].room for name in options.slots):
        parser.error("a room's own 3D scene has no renders of ours to put back")
    if options.focus and len(options.slots) != 1:
        parser.error("--focus needs one slot name")
    credit = {"source": options.source or "", "by": options.by, "licence": options.licence}
    if any(credit.values()) and len(options.slots) != 1:
        parser.error("--source, --by and --licence need one slot name")
    if options.samples and (options.real or options.focus or any(credit.values())):
        parser.error("--samples is used with slot names only")
    if options.list:
        show_list()
        return 0
    if options.samples:
        rows = read_manifest()
        ours = [slot for slot in SLOTS if not SLOTS[slot].room]
        chosen = options.slots or [s for s in ours if s not in rows or rows[s]["treated"]]

        def build(slot):
            return {name: make(slot, name, render(slot, name)) for name in crops_of(slot)}

        with ThreadPoolExecutor(4) as pool:
            for slot, made in zip(chosen, pool.map(build, chosen), strict=True):
                # The 3D room's clear background must stay clear, so it is never treated.
                today = {"added": date.today().isoformat()}
                save(slot, "sample", not SLOTS[slot].clear, made, OUR_RENDER | today)
        print(f"Our renders are in: {', '.join(chosen)}")
        return 0 if report_weight() else 1

    if not INBOX.is_dir() or not any(INBOX.iterdir()):
        INBOX.mkdir(exist_ok=True)
        print(f"Put the pictures in {INBOX} first, named after their slots:\n")
        show_list()
        return 1
    found, problems = inbox(INBOX)
    for problem in problems:
        print(f"  NOT USED  {problem}")
    chosen = options.slots or list(found)
    for slot in chosen:
        if slot not in found:
            print(f"  NOT USED  {slot}: there is no picture for it in {INBOX.name}/")
            problems.append(slot)
            continue
        made = replace(slot, found[slot], options.focus or (50, 50))
        kind = "qnc" if options.real else "sample"
        save(slot, kind, False, made, credit_for(slot, found[slot], **credit))
    if options.real:
        print("\nMarked as QNC's own photos: they show on production, with no tag.")
    else:
        print('\nMarked as samples: they carry the "Sample picture" tag and never show on')
        print("production. For QNC's own photos, run it again with --real.")
    warn_about_credits()
    within = report_weight()
    return 0 if within and not problems else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
