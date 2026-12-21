"""The banner text sits on the pictures, so its contrast is checked against the real pixels.

For each slide and a range of screen widths, this works out where each line of the heading and
text falls on the picture (the same sizes, widths and picture positions as home.css), and finds
the worst pixel behind each line. Headings are large text and need 3:1; the slide text needs
4.5:1 (WCAG AA). Slide 1 has white text; slides 2 and 3 navy text.

The line widths come from Archivo's own measurements (WORDS below, in em, measured from
static/fonts/archivo at the weights, width and tracking the banner uses). Headings are balanced
(text-wrap: balance): the narrowest width that keeps the same number of lines. Each line's box
is the glyph area (Archivo's ascent and descent, 1.088em), centred in its line height.

If a picture, a size, a text or a picture position in home.css changes, change this file too.
"""

import math
from functools import cache
from pathlib import Path

import pytest
from django.conf import settings
from PIL import Image

from core.home_sample import SLIDES

SAMPLE = Path(settings.BASE_DIR) / "static" / "images" / "sample"

# Archivo word widths in em. Headings: weight 640, width 114%, tracking -0.018em. Text: weight
# 400, width 100%. The space follows the same settings.
WORDS = {
    "heading": {
        "Furniture": 4.709, "and": 1.952, "interiors": 4.246, "for": 1.427, "the": 1.681,
        "whole": 3.1, "home": 2.969, "Steel": 2.697, "almirahs": 4.446, "every": 2.875,
        "room": 2.731, "Kitchens": 4.625, "planned": 4.164, "to": 1.05, "fit": 1.001,
        "your": 2.296,
    },
    "text": {
        "Order": 2.567, "sofas,": 2.692, "steel": 2.128, "and": 1.675, "wooden": 3.541,
        "furniture": 3.701, "online,": 2.971, "or": 0.902, "plan": 1.9, "a": 0.545,
        "complete": 4.134, "room": 2.332, "with": 1.808, "us.": 1.349, "Two": 1.899,
        "three": 2.288, "door": 2.039, "almirahs,": 4.082, "lockers": 3.218,
        "storage,": 3.635, "in": 0.788, "colours": 3.288, "that": 1.702, "suit": 1.594,
        "your": 1.968, "home.": 2.818, "Cabinets,": 4.26, "worktops": 4.083,
        "finishes,": 3.701, "measured": 4.472, "for": 1.182, "room.": 2.609,
    },
}  # fmt: skip
SPACE = {"heading": 0.247, "text": 0.209}
GLYPH = 1.088  # Archivo ascent 0.878 + descent 0.21
HEADING_LINE, TEXT_LINE, TEXT_GAP = 1.04, 1.55, 14

WHITE = "#FFFFFF"
NAVY = "#223A52"
TEXT_COLOUR = {"navy": WHITE, "amber": NAVY, "light": NAVY}

PHONES = [(w, h) for w in (320, 360, 375, 390, 414, 430, 480, 540, 599) for h in (600, 690, 780)]
WIDE = [*range(600, 1024, 12), 900, 901, 1023, *range(1024, 1600, 48), *range(1600, 2561, 80)]


def clamp(low, value, high):
    return max(low, min(value, high))


def linear(channel):
    c = channel / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


LINEAR = [linear(c) for c in range(256)]


def luminance(hex_colour):
    r, g, b = (int(hex_colour[i : i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * LINEAR[r] + 0.7152 * LINEAR[g] + 0.0722 * LINEAR[b]


def ratio(a, b):
    high, low = max(a, b), min(a, b)
    return (high + 0.05) / (low + 0.05)


@cache
def luminance_image(name):
    """The picture as a float image of WCAG relative luminance, one value a pixel."""
    with Image.open(SAMPLE / name) as picture:
        rgb = picture.convert("RGB")
    red = [0.2126 * v for v in LINEAR]
    green = [0.7152 * v for v in LINEAR]
    blue = [0.0722 * v for v in LINEAR]
    out = Image.new("F", rgb.size)
    out.putdata([red[r] + green[g] + blue[b] for r, g, b in rgb.get_flattened_data()])
    return out


def wrap(text, kind, size, box):
    lines, current = [], None
    for word in text.split():
        width = WORDS[kind][word] * size
        if current is None:
            current = width
        elif current + SPACE[kind] * size + width <= box:
            current += SPACE[kind] * size + width
        else:
            lines.append(current)
            current = width
    lines.append(current)
    return lines


def balanced(text, size, box):
    count = len(wrap(text, "heading", size, box))
    low, high = 0.0, box
    for _ in range(40):
        middle = (low + high) / 2
        lines = wrap(text, "heading", size, middle)
        if len(lines) <= count and max(lines) <= middle:
            high = middle
        else:
            low = middle
    return wrap(text, "heading", size, high)


def layout(width):
    """What home.css gives at this screen width: picture, positions and text sizes."""
    gutter = clamp(16, 0.044 * width, 64)
    left = max(0, (width - 1440) / 2) + gutter
    if width < 600:  # tall pictures
        return {
            "tall": True, "pos": (0.5, 0.8), "left": left, "top": 28,
            "heading": clamp(33, 0.096 * width, 44), "text": 17,
            "box": width - 2 * gutter,
        }  # fmt: skip
    return {
        "tall": False,
        "pos": (0.25, 1.0) if width <= 1023 else (0.5, 0.6),
        "left": left,
        "top": clamp(32, 0.036 * width, 56),
        "heading": clamp(38, 0.047 * width, 72),
        "text": clamp(17, 0.014 * width, 20),
        "box": min(width, 1440) - 2 * gutter if width > 900 else 408,  # 24em of 17 px text
    }


def line_boxes(index, slide, width):
    """(kind, x0, y0, x1, y1) for each line of the slide's heading and text, in CSS pixels."""
    at = layout(width)
    heading, text = at["heading"], at["text"]
    heading_box = min(at["box"], (12.5 if index == 0 else 9.6) * heading)
    text_box = min(at["box"], (46 if index == 0 else 29) * text)
    boxes, y, left = [], at["top"], at["left"]
    inset = (HEADING_LINE - GLYPH) / 2 * heading
    for line in balanced(slide["title"], heading, heading_box):
        boxes.append(("heading", left, y + inset, left + line, y + HEADING_LINE * heading - inset))
        y += HEADING_LINE * heading
    y += TEXT_GAP
    inset = (TEXT_LINE - GLYPH) / 2 * text
    for line in wrap(slide["text"], "text", text, text_box):
        boxes.append(("text", left, y + inset, left + line, y + TEXT_LINE * text - inset))
        y += TEXT_LINE * text
    return boxes


def worst_ratios(index, width, height):
    slide = SLIDES[index]
    at = layout(width)
    picture = luminance_image(slide["tall"] if at["tall"] else slide["wide"])
    scale = max(width / picture.width, height / picture.height)  # object-fit: cover
    off_x = (width - picture.width * scale) * at["pos"][0]
    off_y = (height - picture.height * scale) * at["pos"][1]
    text = luminance(TEXT_COLOUR[slide["theme"]])
    worst = {}
    for kind, x0, y0, x1, y1 in line_boxes(index, slide, width):
        crop = picture.crop(
            (
                int((x0 - off_x) / scale),
                int((y0 - off_y) / scale),
                math.ceil((x1 - off_x) / scale),
                math.ceil((y1 - off_y) / scale),
            )
        )
        darkest, lightest = crop.getextrema()
        found = min(ratio(text, darkest), ratio(text, lightest))
        worst[kind] = min(worst.get(kind, 99), found)
    return worst


def banner_height(width):
    return clamp(560, width / 2, 760)


def failures(sizes):
    bad = []
    for width, height in sizes:
        for index in range(len(SLIDES)):
            worst = worst_ratios(index, width, height)
            if worst["heading"] < 3 or worst["text"] < 4.5:
                found = {k: round(v, 2) for k, v in worst.items()}
                bad.append(f"slide {index + 1} at {width}x{height}: {found}")
    return bad


def test_slide_colours_and_pictures_are_the_ones_checked():
    assert [s["theme"] for s in SLIDES] == ["navy", "amber", "light"]
    for slide in SLIDES:
        assert set(slide["title"].split()) <= WORDS["heading"].keys()
        assert set(slide["text"].split()) <= WORDS["text"].keys()


def test_phone_banner_text_meets_wcag_aa():
    assert failures(PHONES) == []


def test_tablet_and_desktop_banner_text_meets_wcag_aa():
    assert failures([(w, banner_height(w)) for w in WIDE]) == []


@pytest.mark.parametrize(
    "rule",
    [
        ".hero__media .pic { height: 100%; object-position: 50% 60%; }",
        "@media (max-width: 63.9375em) {\n  .hero__media .pic { object-position: 25% 100%; }",
        "  .hero__media .pic { object-position: 50% 80%; }",
        "  .hero__words { max-width: 25.5rem; }",
        "  .hero__slides { height: clamp(37.5rem, calc(100svh - 92px), 48.75rem); }",
        ".hero__slides { display: grid; height: clamp(35rem, 50vw, 47.5rem); overflow: hidden; }",
        ".hero__title { margin: 0; font-size: clamp(2.375rem, 4.7vw, 4.5rem);",
        "  .hero__title { font-size: clamp(2.0625rem, 9.6vw, 2.75rem); }",
        "h1.hero__title { max-width: 12.5em; }",
        "h2.hero__title { max-width: 9.6em; }",
        ".hero__text { max-width: 29em;",
        "h1.hero__title + .hero__text { max-width: 46em; }",
        "  .hero__copy { padding-top: 1.75rem; }",
    ],
)
def test_home_css_matches_what_this_test_checks(rule):
    css = (Path(settings.BASE_DIR) / "static" / "css" / "home.css").read_text(encoding="utf-8")
    assert rule in css


def test_the_design_as_given_would_fail_where_home_css_differs():
    """Why home.css moves the pictures: with the design's bottom-aligned positions, some text
    falls on light or busy parts of the pictures."""
    original = layout

    def design_layout(width):
        at = original(width)
        if at["tall"] or width > 900:
            at["pos"] = (0.5, 1.0)
        return at

    globals()["layout"] = design_layout
    try:
        assert failures([(540, 600)])  # phones: slides 2 and 3
        assert failures([(901, 560)])  # just over 900 px: slide 2
        assert failures([(1920, 760)])  # wide screens: slide 1
    finally:
        globals()["layout"] = original
