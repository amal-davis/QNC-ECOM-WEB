"""Build the smaller sample pictures in static/images/sample/ from the full-size ones.

Run from the project folder:  .venv\\Scripts\\python scripts\\build_sample_images.py

The full-size pictures (hero.jpg, c_sofas.jpg and so on) come from the approved home page
design and are never changed. This script writes resized copies named <name>-<width>.<ext>,
which the pages list in srcset, so phones download small files. It also cuts the phone
version of the banner (hero-phone-*.jpg): on phones the banner shows a nearly square part of
the picture, so a phone gets that part only. The widths must match WIDTHS in
core/home_sample.py. See CREDITS.txt for where the pictures come from.

room-1 to room-4 are the 3D section's room, from empty to furnished (the motion design).
They keep their transparency (WEBP with alpha).
"""

from pathlib import Path

from PIL import Image

SAMPLE = Path(__file__).resolve().parent.parent / "static" / "images" / "sample"

# Smaller widths to make for each picture. The full-size file is the largest width.
WIDTHS = {
    "hero.jpg": (800, 1200, 1600),
    "c_sofas.jpg": (600, 900),
    "c_steel.jpg": (400, 700),
    "c_wooden.jpg": (400, 700),
    "c_kids.jpg": (400, 700),
    "c_acc.jpg": (400, 700),
    "p_sofa3.jpg": (400, 600),
    "p_almirah.jpg": (400, 600),
    "p_chair.jpg": (400, 600),
    "p_table.jpg": (400, 600),
    "p_cot.jpg": (400, 600),
    "p_shelf.jpg": (400, 600),
    "p_leather.jpg": (400, 600),
    "p_lamp.jpg": (400, 600),
    "room-1.webp": (600, 1000),
    "room-2.webp": (600, 1000),
    "room-3.webp": (600, 1000),
    "room-4.webp": (600, 1000),
    "kitchen.jpg": (600, 900),
    "bedroom.jpg": (600, 900),
    "dining.jpg": (600, 900),
    "living.jpg": (600, 900),
}

# The phone banner: the part of hero.jpg that the phone layout shows (home.css: aspect
# ratio 1 / 0.98, object-position 52% 100%).
PHONE_RATIO = 1 / 0.98
PHONE_X_POSITION = 0.52
PHONE_WIDTHS = (600, 800)

JPEG_QUALITY = 82
WEBP_QUALITY = 82


def resize_to_width(image: Image.Image, width: int) -> Image.Image:
    height = round(image.height * width / image.width)
    return image.resize((width, height), Image.Resampling.LANCZOS)


def save(image: Image.Image, path: Path) -> None:
    if path.suffix == ".webp":
        image.save(path, "WEBP", quality=WEBP_QUALITY, method=6)
    else:
        image.convert("RGB").save(
            path, "JPEG", quality=JPEG_QUALITY, optimize=True, progressive=True
        )
    print(f"{path.name}: {image.width} x {image.height}, {path.stat().st_size:,} bytes")


def phone_crop(hero: Image.Image) -> Image.Image:
    width = round(hero.height * PHONE_RATIO)
    left = round((hero.width - width) * PHONE_X_POSITION)
    return hero.crop((left, 0, left + width, hero.height))


def main() -> None:
    for name, widths in WIDTHS.items():
        source_path = SAMPLE / name
        with Image.open(source_path) as source:
            source.load()
            for width in widths:
                save(
                    resize_to_width(source, width),
                    SAMPLE / f"{source_path.stem}-{width}{source_path.suffix}",
                )
            if name == "hero.jpg":
                crop = phone_crop(source)
                save(crop, SAMPLE / f"hero-phone-{crop.width}.jpg")
                for width in PHONE_WIDTHS:
                    save(resize_to_width(crop, width), SAMPLE / f"hero-phone-{width}.jpg")


if __name__ == "__main__":
    main()
