"""Build the logo and favicon files in static/images/brand/ from the original logo.

Run from the project folder:  .venv\\Scripts\\python scripts\\build_brand_assets.py

The original, static/images/brand/qnc-logo.png (2164 x 965), is never changed. The outputs
are crops and resizes of it only: nothing is redrawn or recoloured. Each file is about twice
the size it is shown at (see docs/DESIGN.md), and saved as an optimised, lossless PNG.
"""

from pathlib import Path

from PIL import Image

BRAND = Path(__file__).resolve().parent.parent / "static" / "images" / "brand"
ORIGINAL = BRAND / "qnc-logo.png"
AMBER = (0xFF, 0xAF, 0x22)

HEADER_CROP = (0, 0, 2164, 790)  # Removes the tagline.
FAVICON_CROP = (738, 14, 1426, 690)  # The N panel, 688 x 676.
FAVICON_SQUARE = 688
FAVICON_SIZES = (32, 180, 512)

# Output widths in pixels: about twice the largest width shown on the page.
HEADER_WIDTH = 360  # Shown at up to 180 px wide (66 px high) on desktop.
FULL_WIDTH = 440  # Shown at up to 220 px wide in the footer.


def resize_to_width(image: Image.Image, width: int) -> Image.Image:
    height = round(image.height * width / image.width)
    return image.resize((width, height), Image.Resampling.LANCZOS)


def save_png(image: Image.Image, name: str) -> None:
    path = BRAND / name
    image.save(path, "PNG", optimize=True)
    print(f"{name}: {image.width} x {image.height}, {path.stat().st_size:,} bytes")


def main() -> None:
    with Image.open(ORIGINAL) as source:
        if source.size != (2164, 965):
            raise SystemExit(f"Expected a 2164 x 965 logo, found {source.size}.")
        # The logo is fully opaque, so dropping the alpha channel changes no colour.
        logo = source.convert("RGBA")
        if logo.getextrema()[3] != (255, 255):
            raise SystemExit("The logo has transparent pixels; this script expects none.")
        logo = logo.convert("RGB")

    save_png(resize_to_width(logo.crop(HEADER_CROP), HEADER_WIDTH), "qnc-logo-header.png")
    save_png(resize_to_width(logo, FULL_WIDTH), "qnc-logo-full.png")

    panel = logo.crop(FAVICON_CROP)
    square = Image.new("RGB", (FAVICON_SQUARE, FAVICON_SQUARE), AMBER)
    square.paste(panel, ((FAVICON_SQUARE - panel.width) // 2, (FAVICON_SQUARE - panel.height) // 2))
    for size in FAVICON_SIZES:
        save_png(square.resize((size, size), Image.Resampling.LANCZOS), f"favicon-{size}.png")


if __name__ == "__main__":
    main()
