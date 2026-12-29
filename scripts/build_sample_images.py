"""Build the smaller sample pictures in static/images/sample/ from the full-size ones.

Run from the project folder:  .venv\\Scripts\\python scripts\\build_sample_images.py
To build one picture only, add its name:  ... build_sample_images.py showroom.jpg

The full-size pictures (slide-1.jpg, c_sofas.jpg and so on) come from the approved home page
designs and are never changed. This script writes resized copies named <name>-<width>.<ext>,
which the pages list in srcset, so phones download small files. The widths must match WIDTHS in
core/home_sample.py. See CREDITS.txt for where the pictures come from.

products/ holds the sample product pictures, set 2 (720 x 720, see products/CREDITS.txt):
their copies are made in the same folder (products/p_bed_oak-400.jpg).

room-1 to room-4 are the 3D section's room, from empty to furnished (the motion design).
They keep their transparency (WEBP with alpha).
"""

from pathlib import Path

from PIL import Image

SAMPLE = Path(__file__).resolve().parent.parent / "static" / "images" / "sample"

# Smaller widths to make for each picture. The full-size file is the largest width.
WIDTHS = {
    "slide-1.jpg": (800, 1200, 1600),
    "slide-2.jpg": (800, 1200, 1600),
    "slide-3.jpg": (800, 1200, 1600),
    "slide-1-tall.jpg": (450, 600),
    "slide-2-tall.jpg": (450, 600),
    "slide-3-tall.jpg": (450, 600),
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
    "showroom.jpg": (600, 1000, 1400),
    # The Home interior pages: crops of the kitchen, and the banner's phone picture.
    "k-wide.jpg": (600,),
    "k-island.jpg": (600,),
    "k-cabinets.jpg": (400,),
    "k-tall.jpg": (340,),
    "k-dining.jpg": (600,),
    "slide-3-phone.jpg": (450, 600),
    # The Contact page's banner on phones: slide-1.jpg cropped to (930, 425, 1830, 1050).
    "slide-1-phone.jpg": (450, 600),
    # Sample product pictures, set 2 (720 x 720): the shop listing.
    "products/p_alm1_grey.jpg": (400, 600),
    "products/p_alm2_beige.jpg": (400, 600),
    "products/p_alm2_white.jpg": (400, 600),
    "products/p_alm3_grey.jpg": (400, 600),
    "products/p_alm3_navy.jpg": (400, 600),
    "products/p_bed_oak.jpg": (400, 600),
    "products/p_bed_teak.jpg": (400, 600),
    "products/p_bunk.jpg": (400, 600),
    "products/p_chair_navy.jpg": (400, 600),
    "products/p_cot_kids_navy.jpg": (400, 600),
    "products/p_cot_steel.jpg": (400, 600),
    "products/p_filing_grey.jpg": (400, 600),
    "products/p_lamp_black.jpg": (400, 600),
    "products/p_locker_navy.jpg": (400, 600),
    "products/p_lsofa_grey.jpg": (400, 600),
    "products/p_shelf_teak.jpg": (400, 600),
    "products/p_side_table.jpg": (400, 600),
    "products/p_sofa1_cream.jpg": (400, 600),
    "products/p_sofa1_rust.jpg": (400, 600),
    "products/p_sofa2_grey.jpg": (400, 600),
    "products/p_sofa2_navy.jpg": (400, 600),
    "products/p_sofa3_cream.jpg": (400, 600),
    "products/p_sofa3_green.jpg": (400, 600),
    "products/p_sofa3_navy.jpg": (400, 600),
    "products/p_sofa3_rust.jpg": (400, 600),
    "products/p_table_oak.jpg": (400, 600),
    "products/p_table_teak6.jpg": (400, 600),
    "products/p_tv_teak.jpg": (400, 600),
    "products/p_velvet_green.jpg": (400, 600),
    "products/p_velvet_navy.jpg": (400, 600),
}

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


def main(names=None) -> None:
    """Build every picture's smaller copies, or only those of the names given."""
    for name, widths in WIDTHS.items():
        if names and name not in names:
            continue
        source_path = SAMPLE / name
        with Image.open(source_path) as source:
            source.load()
            for width in widths:
                save(
                    resize_to_width(source, width),
                    source_path.with_name(f"{source_path.stem}-{width}{source_path.suffix}"),
                )


if __name__ == "__main__":
    import sys

    main(sys.argv[1:])
