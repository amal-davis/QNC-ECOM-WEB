"""Shop by range labels on small phones (below 400 px): one line, 14 px or more, and every
name fits its tile. Widths are measured with the Archivo font file, as the browser draws it
(weight 600, width 108%). No browser."""

import re
from pathlib import Path

import pytest
from django.conf import settings
from PIL import ImageFont

from core import home_sample

STATIC = Path(settings.BASE_DIR) / "static"
FONT = STATIC / "fonts" / "archivo" / "archivo-latin-wdth-normal.woff2"
PADDING_X = 10
PADDING_Y = 6
LINE_HEIGHT = 1.2


def css():
    return (STATIC / "css" / "components.css").read_text(encoding="utf-8")


def media(query):
    rules = css()
    start = rules.index(f"@media ({query})")
    return rules[start : rules.index("\n}", start)]


def clamp(low, vw, high, screen):
    return max(low, min(high, vw / 100 * screen))


def text_width(text, size):
    font = ImageFont.truetype(str(FONT), 100)
    font.set_variation_by_axes([600, 108])
    return font.getlength(text) * size / 100


def small_tile(screen):
    """Width and height of a small tile: the page gutter clamp(16px, 4.4vw, 64px) on each
    side, two columns 8 px apart, shape 1 : 0.86."""
    gutter = clamp(16, 4.4, 64, screen)
    width = (screen - 2 * gutter - 8) / 2
    return width, width * 0.86


def small_label_size(screen):
    return clamp(14, 3.9, 16, screen)


def side_padding(screen):
    return 8 if screen < 340 else PADDING_X


def test_rules_below_400_px():
    rule = media("max-width: 24.99em")
    assert "/* below 400 px */" in rule
    for part in (
        "padding: 6px 10px;",
        "font-size: clamp(14px, 3.9vw, 16px);",
        "font-weight: 600;",
        "line-height: 1.2;",
        "white-space: nowrap;",
        "max-width: 100%;",
    ):
        assert part in rule, part
    assert (
        ".category-panels > li:first-child .tile__tag { font-size: clamp(16px, 4.5vw, 18px); }"
    ) in rule
    # Only this section: the shared tile tab is unchanged.
    assert re.findall(r"^\s*(\.[^{]+)\{", rule, re.M) == [
        ".category-panels .tile__tag ",
        ".category-panels > li:first-child .tile__tag ",
        ".category-panels .tile:hover .tile__tag ",
    ]


def test_less_padding_below_340_px():
    rule = media("max-width: 21.24em")
    assert (
        ".category-panels > li:not(:first-child) .tile__tag "
        "{ padding-inline: 8px; white-space: normal; }"
    ) in rule


def test_from_400_px_up_unchanged():
    rules = css()
    assert "padding: 0.5625rem 1rem 0 0;" in rules  # The shared tab, phones from 400 px.
    assert (
        ".tile__tag { padding: 0.75rem 1.375rem 0.125rem 0; font-size: var(--text-xl); }" in rules
    )


@pytest.mark.parametrize("screen", [320, 339, 340, 360, 375, 390, 399])
def test_every_name_fits_on_one_line(screen):
    names = [panel["name"] for panel in home_sample._ranges()]
    assert names[0] == "Sofas"
    width, height = small_tile(screen)
    size = small_label_size(screen)
    for name in names[1:]:
        box = text_width(name, size) + 2 * side_padding(screen)
        assert box <= width - 2, (screen, name, round(box, 1), round(width, 1))
    # The large first tile, full width, shape 1.2.
    full = screen - 2 * clamp(16, 4.4, 64, screen)
    assert text_width(names[0], clamp(16, 4.5, 18, screen)) + 2 * PADDING_X < full


@pytest.mark.parametrize("screen", [320, 360, 375, 390, 399])
def test_tab_covers_at_most_a_quarter(screen):
    _, height = small_tile(screen)
    tab = 2 * PADDING_Y + LINE_HEIGHT * small_label_size(screen)
    assert tab <= 0.25 * height, (screen, tab, height)


def test_wooden_furniture_needs_the_smaller_padding_at_320_px():
    width, _ = small_tile(320)
    assert text_width("Wooden furniture", 14) + 2 * PADDING_X > width  # 141.7 > 140
    assert text_width("Wooden furniture", 14) + 2 * side_padding(320) <= width - 2  # 137.7
