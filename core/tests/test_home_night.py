"""The home page's night look (static/css/home-night.css): words on pictures pass WCAG 2.2 AA
whatever the picture, type sizes, tap areas, and no effect on other pages.

The pictures will change (scripts/home_pictures.py), so nothing here looks at them: the shade
under the words is worked out over pure white, the worst picture there can be."""

import re
from pathlib import Path

import pytest
from django.conf import settings as django_settings

from core.tests.test_contrast import NON_TEXT, TEXT, contrast, read_colours
from core.tests.test_motion import css_rules

ROOT = Path(django_settings.BASE_DIR)


def css(name="home-night"):
    text = (ROOT / "static" / "css" / f"{name}.css").read_text(encoding="utf-8")
    return re.sub(r"/\*.*?\*/", "", text, flags=re.S)


def over_white(alpha):
    """The night shade at this strength over a white picture, as a hex colour."""
    night = read_colours()["night"]
    channels = (int(night[i : i + 2], 16) for i in (1, 3, 5))
    return "#" + "".join(f"{round(c * alpha + 255 * (1 - alpha)):02X}" for c in channels)


# The shade under each box of words: its selector, and how far the fade reaches.
SHADES = {
    ".opening--slides .opening__words": "3.5rem",
    ".slide::before": "9rem",
    ".slide__inner": "5rem",  # phones
    ".slider__controls": "3.5rem",  # up to 900 px
    ".path__text": "5rem",
    ".night-tile__name": "3.5rem",
    ".band:not(.band--plain)::before": "9rem",
}


@pytest.mark.parametrize(("selector", "fade"), SHADES.items())
def test_words_on_pictures_pass_over_a_white_picture(selector, fade):
    body = next(b for _, s, b in css_rules(css()) if s == selector and "linear-gradient" in b)
    # Solid up to the fade, which is only the box's padding (or the space beside the words).
    solid = re.search(
        r"rgb\(11 21 32 / (0\.\d+)\), rgb\(11 21 32 / (0\.\d+)\) calc\(100% - ([\d.]+rem)\)", body
    )
    assert solid and solid.group(3) == fade
    weakest = min(float(solid.group(1)), float(solid.group(2)))
    assert weakest >= 0.78
    colours = read_colours()
    behind = over_white(weakest)
    for name in ("white", "night-soft"):
        assert contrast(colours[name], behind) >= TEXT, (selector, name)
    assert contrast(colours["amber"], behind) >= NON_TEXT


def test_the_fade_is_only_padding():
    rules = {s: b for media, s, b in css_rules(css()) if not media}
    assert "padding-block: 0.875rem 3.5rem;" in rules[".opening--slides .opening__words"]
    assert "padding-block: 3.25rem 5rem;" in css()  # .slide__inner on phones
    assert "padding-block: 3.5rem 0.75rem;" in css()  # .slider__controls
    assert "padding: 5rem " in rules[".path__text"]
    assert "padding: 3.5rem " in rules[".night-tile__name"]
    # The band's words are 32rem wide; the shade reaches 9rem further.
    wide = {s: b for media, s, b in css_rules(css()) if media}
    assert "+ 41rem)" in wide[".band:not(.band--plain)::before"]
    assert ".band__text { width: 32rem; }" in css()
    # The slider's words and controls, the same.
    assert "+ 41rem)" in wide[".slide::before"]
    assert ".slide__text { width: 32rem; }" in css()
    assert "max-width: 32rem" in wide[".slider__row"]


def test_sample_tag_passes_over_a_white_picture():
    rule = re.search(r"\.night-sample \{([^}]*)\}", css()).group(1)
    alpha = float(re.search(r"rgb\(11 21 32 / (0\.\d+)\)", rule).group(1))
    assert contrast(read_colours()["night-soft"], over_white(alpha)) >= TEXT


def test_nothing_under_14_px_and_thin_type_only_when_large():
    text = css() + css("plan-scene")
    for _media, selector, body in css_rules(text):
        for value in re.findall(r"font-size:\s*([^;]+);", body):
            smallest = re.search(r"(?:clamp\()?([\d.]+)rem", value)
            if smallest:
                assert float(smallest.group(1)) >= 0.875, (selector, value)
        weight = re.search(r"font-weight:\s*(\d+)", body)
        if weight and int(weight.group(1)) < 400:
            assert re.search(r"h1, h2|tagline|^\.plan3d--night h2$", selector), selector
    # Every heading that takes the thin weight is at least 24 px.
    sizes = re.findall(r"(?:h2|tagline)[^{}]*\{[^}]*font-size:\s*clamp\(([\d.]+)rem", text)
    assert len(sizes) >= 6
    assert min(map(float, sizes)) >= 1.5


def test_only_treated_pictures_are_darkened():
    """New pictures are shown as they are supplied."""
    for _media, selector, body in css_rules(css()):
        if "filter:" in body or "radial-gradient" in body:
            assert selector.startswith(".is-treated"), selector


def test_no_effect_on_other_pages():
    """Every rule is under a name that only the home page (and /ui/) uses."""
    ours = re.compile(
        r"^(\.motion |\.js |\.no-js )?(body\.night-page|\.slide|\.night|\.btn--night"
        r"|\.path|\.opening|\.band|\.visit|\.is-treated)"
    )
    for _media, selector, _body in css_rules(css()):
        for part in re.split(r",(?![^()]*\))", selector):
            assert ours.match(part.strip()), part
    uses = [
        path.name
        for path in (ROOT / "templates").rglob("*.html")
        if "css/home-night.css" in path.read_text(encoding="utf-8")
    ]
    assert sorted(uses) == ["home.html", "ui_preview.html"]


def test_whole_panels_and_tiles_can_be_tapped():
    text = " ".join(css().split())
    assert '.path .btn::after { content: ""; position: absolute; inset: 0; }' in text
    assert ".path { position: relative;" in text
    # .btn has the shared minimum height; the plain links take it too.
    assert "min-height: var(--tap-size)" in re.search(r"\.night-link \{([^}]*)\}", text).group(1)


def test_colours_come_from_the_tokens():
    assert not re.search(r"#[0-9A-Fa-f]{3,8}\b(?![^{}]*\{)", css())
