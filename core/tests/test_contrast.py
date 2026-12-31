"""WCAG 2.2 AA contrast for every colour pair the design uses (docs/DESIGN.md, "Colours").

The colours are read from static/css/tokens.css, so a change there is checked here.
Normal text needs 4.5:1. Focus outlines, input borders and icons need 3:1.
"""

import re
from pathlib import Path

import pytest
from django.conf import settings

TOKENS = Path(settings.BASE_DIR) / "static" / "css" / "tokens.css"

TEXT = 4.5
NON_TEXT = 3.0

# (foreground, background, minimum ratio, where it is used)
PAIRS = [
    ("ink", "white", TEXT, "body text"),
    ("ink", "panel", TEXT, "text on panels, messages and placeholders"),
    ("navy", "white", TEXT, "links and secondary buttons"),
    ("navy", "panel", TEXT, "links on panels, secondary button hover"),
    ("muted", "white", TEXT, "help text, MRP, stock lines, search placeholder"),
    ("muted", "panel", TEXT, "placeholder labels, disabled buttons"),
    ("white", "navy", TEXT, "header, footer, current page number"),
    ("white", "deep", TEXT, "dark button hover"),
    ("navy-link", "navy", TEXT, "footer links and contact details"),
    ("navy-small", "navy", TEXT, "footer copyright and GSTIN line"),
    ("amber", "navy", TEXT, "footer headings and arrows on navy"),
    ("navy", "amber", TEXT, "primary button, offer panel, cart count, discount badge"),
    ("navy", "amber-hover", TEXT, "primary button and search button hover"),
    ("white", "navy", TEXT, "dark button (Chat on WhatsApp, See the offer)"),
    ("amber", "deep", TEXT, "amber accents if they sit on the deep navy"),
    ("success", "white", TEXT, "'N% off' on cards and the product page"),
    ("error", "white", TEXT, "field errors"),
    ("error", "panel", TEXT, "field errors in the Home interior enquiry"),
    ("error", "error-panel", TEXT, "the enquiry's error line"),
    ("white", "success", TEXT, "success badge"),
    ("white", "error", TEXT, "error badge"),
    ("success", "panel", NON_TEXT, "success message icon"),
    ("error", "panel", NON_TEXT, "error message icon"),
    ("ink", "white", NON_TEXT, "focus outline on white"),
    ("ink", "panel", NON_TEXT, "focus outline on panel"),
    ("amber", "navy", NON_TEXT, "focus outline on navy"),
    ("navy", "amber", NON_TEXT, "focus outline on amber"),
    ("ink", "amber", NON_TEXT, "focus outline on the amber search button"),
    ("navy", "amber", NON_TEXT, "dark button edge on the amber offer panel"),
    ("muted", "white", NON_TEXT, "text input, select and textarea borders"),
    ("error", "white", NON_TEXT, "invalid input border"),
    ("navy", "white", NON_TEXT, "checkbox"),
    ("ink", "white", NON_TEXT, "secondary button outline"),
    ("navy-soft", "navy", TEXT, "checkout steps still to come"),
    ("navy-link", "deep", TEXT, "the tracking page's lead text"),
    ("sample-text", "sample-panel", TEXT, "'Sample' labels"),
    ("ink", "sample-panel", TEXT, "the sample payment notice"),
    ("ink", "note-panel", TEXT, "the made-to-order note"),
    ("note-icon", "note-panel", NON_TEXT, "the made-to-order note's icon"),
    ("ink", "error-panel", TEXT, "failed payment message"),
    ("navy", "error-panel", TEXT, "links in the failed payment message"),
    ("error", "error-panel", NON_TEXT, "failed payment icon"),
    ("muted", "selected", TEXT, "text in a selected box"),
    ("navy", "white", NON_TEXT, "selected payment method's edge"),
    # The home page's night palette. Words on its pictures: test_home_night.py.
    ("white", "night", TEXT, "home page headings and text"),
    ("white", "night-raised", TEXT, "review cards, the 3D band and showroom on phones"),
    ("night-soft", "night", TEXT, "home page help text, MRP and stock lines"),
    ("night-soft", "night-raised", TEXT, "lead lines, labels, product and town"),
    ("night-saving", "night", TEXT, "'N% off' on the home page's cards"),
    ("night", "amber", TEXT, "outline buttons while pointed at, Book a consultation"),
    ("night", "amber-hover", TEXT, "Book a consultation while pointed at"),
    ("amber", "night", NON_TEXT, "outline button edges, focus outline"),
    ("amber", "night-raised", NON_TEXT, "outline button edges, focus outline, stars"),
    ("night-line", "night", NON_TEXT, "review slider buttons"),
    ("night-line", "night-raised", NON_TEXT, "the Sample tag's edge"),
]


def read_colours() -> dict[str, str]:
    found = re.findall(r"--color-([a-z-]+):\s*(#[0-9A-Fa-f]{6});", TOKENS.read_text())
    return dict(found)


def luminance(hex_colour: str) -> float:
    channels = []
    for i in (1, 3, 5):
        c = int(hex_colour[i : i + 2], 16) / 255
        channels.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = channels
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_tokens_have_the_agreed_colours():
    assert read_colours() == {
        "navy": "#223A52",
        "deep": "#1A2E42",
        "amber": "#FFAF22",
        "amber-hover": "#FFC04D",
        "ink": "#16283A",
        "muted": "#5B6875",
        "panel": "#EEF1F4",
        "mist": "#E4E8EA",
        "line": "#D3DAE1",
        "white": "#FFFFFF",
        "success": "#1E7A46",
        "error": "#B3261E",
        "navy-link": "#DBE3EA",
        "navy-small": "#C3CED8",
        "navy-rule": "#3C5269",
        "navy-line": "#48607A",
        "navy-soft": "#AAB8C6",
        "sample-panel": "#FFF4DC",
        "sample-text": "#7A4B00",
        "sample-line": "#F0C56B",
        "note-panel": "#FFF8EA",
        "note-icon": "#8A5600",
        "error-panel": "#FBECEB",
        "selected": "#F8FAFB",
        "card-line": "#B9C4CF",
        "field-hover": "#A9B5C1",
        "night": "#0B1520",
        "night-raised": "#121F2D",
        "night-soft": "#B9C4CE",
        "night-line": "#6F879E",
        "night-saving": "#7BC89A",
        "night-edge": "#2A3D50",
    }


@pytest.mark.parametrize("foreground, background, minimum, used_for", PAIRS)
def test_contrast_meets_wcag_aa(foreground, background, minimum, used_for):
    colours = read_colours()
    ratio = contrast(colours[foreground], colours[background])
    assert ratio >= minimum, f"{foreground} on {background} ({used_for}): {ratio:.2f}:1"


def test_navy_divider_lines_are_decorative_only():
    """The divider colours on navy are too faint for text or controls; they are lines only."""
    colours = read_colours()
    for name in ("navy-rule", "navy-line"):
        assert contrast(colours[name], colours["navy"]) < NON_TEXT


def test_amber_is_never_text_on_white():
    """The reason for the rule: amber on white fails even the 3:1 non-text minimum."""
    colours = read_colours()
    assert contrast(colours["amber"], colours["white"]) < NON_TEXT


def test_amber_text_is_used_only_on_navy():
    """In the site CSS, amber text or icons appear only in rules scoped to a navy surface."""
    navy_scopes = (
        ".site-header",
        ".site-footer",
        ".surface-navy",
        ".night",
        ".plan3d",  # night or navy
    )
    # The approved exception (docs/DESIGN.md, "Colours"): the review cards' large quote mark,
    # which is decorative and hidden from screen readers (checked in test_testimonials.py).
    decorative = {".reviews__quote"}
    css_dir = Path(settings.BASE_DIR) / "static" / "css"
    names = ("base.css", "components.css", "home.css", "home-night.css", "checkout.css")
    for name in (*names, "orders.css", "plan-scene.css"):
        css = re.sub(r"/\*.*?\*/", "", css_dir.joinpath(name).read_text(), flags=re.S)
        for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
            if re.search(r"(?<![-\w])color:\s*var\(--color-amber\)", body):
                selectors = [s.strip() for s in selector.split(",")]
                for sel in selectors:
                    if sel in decorative:
                        continue
                    assert sel.startswith(navy_scopes), f"{name}: amber text in '{sel}'"
