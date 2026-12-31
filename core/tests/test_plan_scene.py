"""The home page's scroll-driven 3D scene (docs/DESIGN.md section 8.1.1): the stages, the figures
from calculate_gst, standing still without JavaScript or with reduced motion, and the plain band
without prices on production. tools/layout_check.py scrolls to each stage in a real browser."""

import re
from decimal import Decimal

import pytest

from core import home_pictures, home_sample
from core.tax import CodeType, calculate_gst
from core.templatetags.money import inr
from core.tests.test_home import get_home, section
from core.tests.test_home_pictures import set_rows
from core.tests.test_motion import css_rules, read

STEPS = [
    "Enter your room size",
    "Place furniture and choose finishes",
    "Get a quotation with GST",
]
REAL = {f"3d_step_{n}": "qnc" for n in (1, 2, 3, 4)}


def band_of(client):
    return section(get_home(client), 'id="design-3d"')


def steps_in(band):
    return re.findall(r"<li><span>([^<]+)</span></li>", band)


def attributes(band, marker, name):
    tag = re.search(rf"<dd {marker}[^>]*>", band).group()
    return re.findall(rf'{name}-\d="([^"]*)"', tag)


def scene_js():
    return " ".join(read("js/home.js").split())


# ---------- The figures ----------


def expected(count):
    """GST and total of the first lines, worked out here on their own."""
    lines = home_sample.sample_estimate()["lines"][:count]
    if not lines:
        return Decimal(0), Decimal(0)
    result = calculate_gst(
        [
            {
                "unit_price": line["amount"],
                "quantity": 1,
                "hsn_code": "9403",
                "code_type": CodeType.HSN,
                "gst_rate": Decimal(18),
                "price_includes_tax": False,
            }
            for line in lines
        ],
        "32",
    )
    return result.tax_total, result.total


@pytest.mark.django_db
def test_every_stage_has_the_figures_of_calculate_gst(client):
    band = band_of(client)
    figures = [expected(count) for count in home_sample.PLANNER_STAGE_LINES]
    assert attributes(band, "data-scene-gst", "data-stage") == [inr(gst) for gst, _ in figures]
    assert attributes(band, "data-scene-total", "data-stage") == [inr(t) for _, t in figures]
    values = attributes(band, "data-scene-total", "data-value")
    assert [Decimal(value) for value in values] == [total for _, total in figures]
    assert values == ["0", "49560", "68440", "93810"]


@pytest.mark.django_db
def test_lines_come_in_at_their_stage(client):
    band = band_of(client)
    lines = re.findall(r'<div data-from-stage="(\d)"><dt>([^<]+)</dt><dd>([^<]+)</dd>', band)
    assert lines == [
        ("2", "Curved sofa", "₹42,000"),
        ("3", "Lounge chair", "₹9,500"),
        ("3", "Coffee table", "₹6,500"),
        ("4", "Shelf, sideboard, lamp", "₹21,500"),
    ]
    for stage, count in enumerate(home_sample.PLANNER_STAGE_LINES, 1):
        assert sum(int(first) <= stage for first, _, _ in lines) == count


def test_the_script_has_no_money_maths():
    js = scene_js()
    # It swaps in the page's own text, and moves the total between two of the page's figures.
    assert 'gst.textContent = gst.getAttribute("data-stage-" + step);' in js
    assert ': total.getAttribute("data-stage-" + step);' in js
    assert "value = Math.round(start + (end - start) * part);" in js
    assert "(now - began) / 500" in js
    for maths in ("1.18", "0.18", "/ 118", "* 18", "rate", "reduce(", "price", "tax", "42000"):
        assert maths not in js.lower(), maths
    # The one sum is the count's own.
    assert len(re.findall(r"value\s*[-+*/]?=[^=]", js)) == 3  # var, first value, the count


# ---------- The stages ----------


def test_stage_thresholds():
    js = scene_js()
    assert "show(k < 0.24 ? 1 : k < 0.46 ? 2 : k < 0.68 ? 3 : 4);" in js
    assert "[[0, 0.24], [0.24, 0.68], [0.68, 0.92]].forEach" in js
    assert "var now = [0, 1, 1, 2][step - 1];" in js
    # Phones and short screens: from 80% down the screen, over 62% of its height.
    assert "window.scrollY - height * 0.8;" in js and "length = height * 0.62;" in js


def test_the_section_holds_on_large_screens_only():
    query = "(min-width: 56.3125em) and (min-height: 42.5em)"  # 901 x 680 px
    assert f'window.matchMedia("{query}")' in scene_js()
    held = [
        (media, body)
        for media, selector, body in css_rules(read("css/home-night.css"))
        if "sticky" in body or "320vh" in body
    ]
    assert len(held) == 2
    for media, _ in held:
        assert media == [f"@media screen and (prefers-reduced-motion: no-preference) and {query}"]
    sticky = held[1][1]
    assert "top: var(--header-small-height);" in sticky
    assert "height: calc(100vh - var(--header-small-height));" in sticky


def test_one_passive_scroll_listener_and_no_layout_work_in_it():
    js = scene_js()
    assert js.count('addEventListener("scroll"') == 1
    assert 'window.addEventListener("scroll", ask, { passive: true });' in js
    assert "window.requestAnimationFrame(frame);" in js
    loop = js[js.index("function frame()") : js.index("function measure()")]
    loop += js[js.index("function countTo(") : js.index("// Reads only the scroll")]
    for layout in ("getBoundingClientRect", "getComputedStyle", "offset", "client", "innerHeight"):
        assert layout not in loop, layout


@pytest.mark.django_db
def test_each_room_is_a_layer_and_the_earlier_ones_wait(client):
    band = band_of(client)
    waiting = re.search(r"<template data-scene-rooms>(.*?)</template>", band, re.S).group(1)
    page = band.replace(waiting, "")
    assert re.findall(r'data-room="(\d)"', waiting) == ["1", "2", "3"]
    assert re.findall(r'data-room="(\d)"', page) == ["4"]
    assert band.count('loading="lazy"') == 4 and "fetchpriority" not in band
    for size in ("4.4 m", "3.8 m"):
        assert size in waiting and size not in page
    assert '<svg class="scene__size"' in waiting and 'aria-hidden="true"' in waiting
    js = scene_js()
    assert "template.content.cloneNode(true)" in js
    assert 'rootMargin: "100% 0px 100% 0px"' in js  # one screen before the section


# ---------- Standing still ----------


@pytest.mark.django_db
def test_without_motion_the_page_is_the_finished_scene(client):
    band = band_of(client)
    assert "data-step" not in band and "is-waiting" not in band and "is-now" not in band
    assert steps_in(band) == STEPS
    assert "<h3>Sample estimate</h3>" in band
    assert re.search(r"<dd data-scene-gst[^>]*>₹14,310</dd>", band)
    assert re.search(r"<dd data-scene-total[^>]*>₹93,810</dd>", band)
    assert "if (!motion || !motion.ok) return;" in scene_js()
    # Only .motion, inside the reduced-motion guard, hides or shortens anything.
    for media, selector, body in css_rules(read("css/home-night.css")):
        if ".scene" in selector and re.search(r"opacity|scaleX|translate|sticky", body):
            assert selector.startswith(".motion "), selector
            assert media[0].startswith("@media screen and (prefers-reduced-motion: no-preference)")


def test_screen_readers_get_the_full_estimate_once():
    js = scene_js()
    assert 'still.className = "visually-hidden";' in js
    assert 'estimate.setAttribute("aria-hidden", "true");' in js
    assert "aria-live" not in js


# ---------- Production ----------


@pytest.mark.django_db
@pytest.mark.parametrize("enabled", [False, True])
def test_production_has_the_plain_band_without_prices(client, settings, enabled):
    settings.SHOW_SAMPLE_CONTENT = False
    settings.PLANNER_ENABLED = enabled
    band = band_of(client)
    assert steps_in(band) == STEPS
    assert ("Start designing" if enabled else "Plan your room with us") in band
    for gone in ("data-scene", "scene__", "<img", "<template", "₹", "estimate", "Sample"):
        assert gone not in band, gone


@pytest.mark.django_db
def test_real_pictures_show_on_production_still_without_prices(client, settings, monkeypatch):
    settings.SHOW_SAMPLE_CONTENT = False
    set_rows(monkeypatch, **(REAL | {"3d_step_2": "sample"}))
    assert "data-scene" not in band_of(client)  # one layer is still a sample
    set_rows(monkeypatch, **REAL)
    band = band_of(client)
    assert " data-scene>" in band and band.count("scene__layer") == 4
    for gone in ("₹", "scene__estimate", "Sample"):
        assert gone not in band, gone


def test_the_script_works_without_an_estimate():
    js = scene_js()
    assert "if (estimate) {" in js and "if (!estimate) return;" in js


# ---------- Look ----------


def test_night_colours_and_an_amber_line_over_the_total():
    rules = {}
    for media, selector, body in css_rules(read("css/home-night.css")):
        if not media:
            rules[selector] = rules.get(selector, "") + body
    assert "background: var(--color-night);" in rules[".scene"]
    assert "background: var(--color-night-raised);" in rules[".scene__estimate"]
    total = rules[".scene__estimate dl > .scene__total"]
    assert "border-top: 1.5px solid var(--color-amber);" in total
    assert "stroke: var(--color-amber);" in rules[".scene__size path"]
    assert "background: var(--color-amber);" in rules[".scene .night-steps li::after"]


def test_the_four_layers_have_one_framing_and_a_clear_background():
    from PIL import Image

    for n in (1, 2, 3, 4):
        slot = home_pictures.SLOTS[f"3d-step-{n}"]
        assert slot.clear and slot.phone is None and slot.desktop.size == (1400, 1200)
        row = home_pictures.manifest()[f"3d-step-{n}"]
        assert (row["crops"]["desktop"]["width"], row["treated"]) == (1400, False)
        for extension in ("avif", "webp"):
            name = home_pictures.file_name(f"3d-step-{n}", "desktop", 1400, extension)
            with Image.open(home_pictures.DIRECTORY / name) as image:
                assert image.size == (1400, 1200)
                assert image.convert("RGBA").getpixel((2, 2))[3] == 0, name
