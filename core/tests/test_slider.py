"""The home page's dark banner slider (templates/home/banner.html, static/js/slider.js; docs/
DESIGN.md section 8.0): its place, content and links, what shows without pictures or JavaScript,
and the script's rules for playing, holding, keys, focus and screen readers.

The script was also tried in a real browser when it was built; these checks keep its rules from
changing by accident. tools/layout_check.py measures each slide."""

import re
from pathlib import Path

import pytest
from django.conf import settings as django_settings

from core import home_pictures, home_sample, launch
from core.tests.test_home import get_home, main_of
from core.tests.test_home_pictures import set_rows
from core.tests.test_motion import css_rules

STATIC = Path(django_settings.BASE_DIR) / "static"
TITLES = [
    "Furniture and interiors for the whole home",
    "Steel almirahs for every room",
    "Kitchens planned to fit your home",
]


def js():
    return (STATIC / "js" / "slider.js").read_text(encoding="utf-8")


def css():
    return " ".join((STATIC / "css" / "home-night.css").read_text(encoding="utf-8").split())


def slider_of(html):
    start = html.index('<section class="slider')
    return html[start : html.index("</section>", start)]


def slides_of(html):
    return re.split(r'<div class="slide[ "]', slider_of(html))[1:]


# ---------- Place, headings, words and links ----------


@pytest.mark.django_db
def test_first_under_the_header_with_the_two_paths_right_below(client):
    html = main_of(get_home(client))
    assert html.index("<section") == html.index('<section class="slider')
    assert re.search(r'</section>\s*<div class="paths">', html)


@pytest.mark.django_db
def test_one_steady_h1_and_h2_slide_headings(client):
    html = get_home(client)
    assert html.count("<h1") == 1
    h1 = '<h1 class="container" id="home-title">Furniture and home interiors</h1>'
    assert html.index(h1) < html.index('<section class="slider')
    assert "<h1" not in slider_of(html)
    assert re.findall(r"<h2>([^<]+)</h2>", slider_of(html)) == TITLES


@pytest.mark.django_db
def test_messages_and_links_of_the_old_slides(client):
    html = get_home(client)
    slides = slides_of(html)
    links = [("/shop/", "Shop all furniture"), ("/shop/steel/", "See steel furniture")]
    links.append(("/home-interior/", "See home interior"))
    for slide, (url, button) in zip(slides, links, strict=True):
        assert re.findall(r"<a [^>]*>[^<]*</a>", slide) == [
            f'<a class="btn btn--night" href="{url}">{button}</a>'
        ]
        assert slide.count('class="slide__line"') == 1
        page = client.get(url)
        assert page.status_code == 200
        assert "This page is being prepared." not in page.content.decode()


@pytest.mark.django_db
def test_the_tagline_is_a_small_line_over_the_first_heading_only(client):
    html = main_of(get_home(client))
    assert html.count("Quality Never Compromise") == 1
    first = slides_of(html)[0]
    assert first.index('<p class="slide__small">Quality Never Compromise</p>') < first.index("<h2")


# ---------- Accessibility ----------


@pytest.mark.django_db
def test_labels_and_controls(client):
    slider = slider_of(get_home(client))
    assert 'aria-label="Featured" aria-roledescription="carousel" data-slider' in slider
    assert re.findall(r'role="group" aria-label="([^"]+)"', slider) == [
        "Slide 1 of 3",
        "Slide 2 of 3",
        "Slide 3 of 3",
    ]
    controls = slider[slider.index("data-slider-controls") :]
    # Hidden until the script runs, so without JavaScript there is no button that does nothing.
    assert controls.startswith("data-slider-controls hidden>")
    assert re.findall(r'<button [^>]*aria-label="([^"]+)"', controls) == [
        *[f"Slide {n} of 3: {title}" for n, title in enumerate(TITLES, start=1)],
        "Previous slide",
        "Pause slides",
        "Next slide",
    ]
    assert '<p class="visually-hidden" aria-live="polite" data-slider-say></p>' in slider


def test_hidden_slides_cannot_be_reached():
    script = js()
    assert "slide.inert = i !== at;" in script
    # Not drawn either, so not even before the script has run.
    assert ".js .slide:not(.is-on):not(.was-on) { visibility: hidden; }" in css()
    # Focus on a slide's button moves to the new slide's button, never to nowhere.
    swap = script[script.index("function place(") : script.index("function swap(")]
    assert swap.index("var hadFocus = old.contains(document.activeElement);") < swap.index(
        "paint();"
    )
    assert 'if (hadFocus) next.querySelector("a").focus({ preventScroll: true });' in swap


def test_only_a_change_by_hand_is_announced():
    script = js()
    assert "if (byHand) {\n        say.textContent =" in script
    assert script.count("say.textContent") == 1
    assert '"Slide " + (to + 1) + " of " + n + ": "' in script
    assert "go(at + 1, false);" in script  # the clock


# ---------- Playing and holding ----------


def test_the_line_is_the_clock_and_plays_only_with_motion_allowed():
    text = (STATIC / "css" / "home-night.css").read_text(encoding="utf-8")
    playing = [(m, s, b) for m, s, b in css_rules(text) if "slide-fill" in b or "slide-zoom" in b]
    assert len(playing) == 2
    for media, selector, _body in playing:
        assert media == ["@media screen and (prefers-reduced-motion: no-preference)"]
        assert selector.startswith(".js ")
    fill = next(body for _, _, body in playing if "slide-fill" in body)
    seconds = float(re.search(r"slide-fill ([\d.]+)s", fill).group(1))
    assert 6 <= seconds <= 7
    # Nothing else moves the slides on: no timer, only the end of the line.
    script = js()
    assert "setInterval" not in script
    # Waiting for a picture (at most 1.2 s), and forgetting a drag.
    assert re.findall(r"setTimeout\((?:done|function \(\) \{\s*dragged = false)", script)
    assert script.count("setTimeout") == 2
    assert 'if (event.animationName === "slide-fill") go(at + 1, false);' in script


def test_reduced_motion_has_no_fade_and_no_pause_button():
    script = js()
    assert 'window.matchMedia("(prefers-reduced-motion: reduce)")' in script
    assert "if (still.matches || !next.animate) return;" in script
    assert "pause.hidden = still.matches;" in script


def test_pause_button_stops_the_clock_and_the_zoom():
    script = js()
    assert 'root.classList.toggle("is-paused")' in script
    assert 'paused ? "Play slides" : "Pause slides"' in script
    rules = css()
    assert ".js .slider:not(.is-paused) .slider__mark.is-now i::before { animation:" in rules
    assert ".js .slider:is(.is-paused, .is-holding) .pic," in rules
    assert ".slider.is-paused .slider__icon-play { display: block; }" in rules


def test_what_holds_the_clock():
    script = js()
    for name in ("mouse", "focus", "drag", "tab", "away"):
        assert f'hold("{name}", ' in script, name
    assert 'event.target.matches(":focus-visible")' in script
    assert (
        ".js .slider.is-holding .slider__mark.is-now i::before { animation-play-state: paused; }"
        in css()
    )


def test_the_hold_is_as_strong_as_the_rule_that_plays():
    """With one class fewer the hold lost, and the slides went on under the mouse."""
    text = (STATIC / "css" / "home-night.css").read_text(encoding="utf-8")
    rules = [(s, b) for _, s, b in css_rules(text) if ".slider__mark" in s and "animation" in b]
    (plays, _), (holds, body) = rules
    assert "animation-play-state: paused" in body
    assert holds.split(",")[-1].count(".") >= plays.count(".")


def test_arrow_keys():
    script = js()
    assert 'event.key === "ArrowRight"' in script and 'event.key === "ArrowLeft"' in script
    assert "event.altKey || event.ctrlKey" in script  # Alt+Left is the browser's Back


# ---------- Dragging (tools/slider_check.py tries it in a real browser) ----------


def test_a_drag_uses_pointer_events_and_leaves_up_and_down_to_the_page():
    script = js()
    for name in ("pointerdown", "pointermove", "pointerup", "pointercancel"):
        assert f'addEventListener("{name}"' in script, name
    assert "touchstart" not in script and "mousedown" not in script
    assert "touch-action: pan-y;" in css()
    assert "if (Math.abs(press.dx) <= dy) {" in script  # only a mainly sideways movement


def test_when_a_drag_changes_the_slide():
    script = js()
    assert "var SNAP = 0.15;" in script
    assert "Math.abs(press.dx) > SNAP * press.width" in script
    assert "Math.abs(fast) > FLICK" in script
    # Reduced motion: it jumps, whichever way it goes.
    land = script[script.index("function land(") : script.index("track.addEventListener(")]
    assert land.index("if (still.matches ||") < land.index("slide.animate(")


def test_a_drag_is_never_a_click_and_selects_nothing():
    script = js()
    assert re.search(r"if \(!dragged\) return;.*?event.preventDefault\(\);", script, re.S)
    assert 'track.addEventListener("dragstart"' in script
    rules = css()
    assert "cursor: grab; user-select: none; }" in rules
    assert "{ cursor: grabbing; }" in rules
    assert ".slider :is(img, a) { -webkit-user-drag: none; }" in rules


def test_autoplay_waits_for_the_drag_and_starts_again():
    script = js()
    land = script[script.index("landing = function") : script.index("if (still.matches || !from")]
    assert 'hold("drag", true);' in script
    assert land.index('hold("drag", false);') < land.index("restartClock();")


# ---------- Without JavaScript ----------


@pytest.mark.django_db
def test_without_javascript_the_other_slides_are_listed(client):
    slides = slides_of(get_home(client))
    assert slides[0].startswith("is-on")
    for slide in slides[1:]:
        outside = re.sub(r"<template.*?</template>", "", slide, flags=re.S)
        assert "<h2>" in outside and "<a class=" in outside and "<img" not in outside
        assert " inert" not in outside
    assert ".no-js .slide + .slide .slide__media" in css()
    # Everything that hides or stacks a slide needs the js class.
    text = (STATIC / "css" / "home-night.css").read_text(encoding="utf-8")
    for _media, selector, body in css_rules(text):
        if "visibility: hidden" in body or "grid-area: 1 / 1" in body:
            assert selector.startswith(".js "), selector


# ---------- Pictures ----------


@pytest.mark.django_db
def test_only_the_first_picture_loads_with_the_page(client):
    html = get_home(client)
    first, *others = slides_of(html)
    assert 'fetchpriority="high"' in first and "<template" not in first
    for number, slide in enumerate(others, start=2):
        template = re.search(r"<template data-slide-picture>(.*?)</template>", slide, re.S)
        assert f"slide-{number}-phone-" in template.group(1)
        assert "<img" not in slide.replace(template.group(0), "")
    preloads = re.findall(r'<link rel="preload" as="image"[^>]*>', html)
    assert len(preloads) == 2 and all("slide-1-" in tag for tag in preloads)
    script = js()
    assert 'window.addEventListener("load", loadAll);' in script


def test_slots_are_large_enough():
    for number in (1, 2, 3):
        slot = home_pictures.SLOTS[f"slide-{number}"]
        assert slot.desktop.size == (2560, 1440) and slot.phone.size == (1080, 1920)


@pytest.mark.django_db
def test_hidden_on_production_without_real_pictures(client, settings):
    settings.SHOW_SAMPLE_CONTENT = False
    html = get_home(client)
    for gone in ('class="slider', "slider.js", "Quality Never Compromise</p>", *TITLES):
        assert gone not in html, gone
    main = main_of(html)
    assert main.index('id="home-title"') < main.index('class="paths"')
    assert "opening--slides" not in main


@pytest.mark.django_db
def test_production_shows_only_the_slides_with_a_real_picture(client, settings, monkeypatch):
    settings.SHOW_SAMPLE_CONTENT = False
    set_rows(monkeypatch, slide_2="qnc")
    html = get_home(client)
    assert re.findall(r"<h2>([^<]+)</h2>", slider_of(html)) == TITLES[1:2]
    # One slide is a plain banner: no controls, no slide numbers, no script.
    assert 'class="slider slider--one"' in html and "slider.js" not in html
    for part in ("<button", "aria-live", "Slide 1 of 1"):
        assert part not in slider_of(html)
    assert "Quality Never Compromise</p>" in html
    set_rows(monkeypatch, slide_2="qnc", slide_3="qnc")
    html = get_home(client)
    assert 'aria-label="Slide 2 of 2"' in html and "slider.js" in html


def test_launch_check_asks_for_the_three_photos():
    listed = [what for page, what in launch.picture_slots() if page == "Home page"]
    for number in (1, 2, 3):
        name = f"slide-{number}"
        assert home_pictures.is_real(name) or any(f"({name})" in what for what in listed)
    assert [slide["slot"] for slide in home_sample.SLIDES] == ["slide-1", "slide-2", "slide-3"]


# ---------- Size ----------


def test_heights():
    rules = css()
    assert "min-height: clamp(520px, 78vh, 820px);" in rules  # from 901 px
    phone = rules[rules.index("@media (max-width: 37.4375em)") :]
    phone = phone[: phone.index("@media (min-width: 37.5em)")]
    assert "min-height: clamp(600px, calc(100svh - var(--header-space)), 780px);" in phone
    assert "object-position: 50% 100%;" in phone  # anchored at the bottom
    assert "linear-gradient(to bottom," in phone  # the shade fades from the top down


@pytest.mark.django_db
def test_tall_pictures_on_phones_only(client):
    html = get_home(client)
    first = slides_of(html)[0]
    phone = re.search(r'<source[^>]*media="\(max-width: 37.4375em\)"[^>]*>', first).group(0)
    assert "slide-1-phone-" in phone
    preloads = re.findall(r'<link rel="preload" as="image"[^>]*>', html)
    assert 'media="(max-width: 37.4375em)"' in preloads[0]
    assert 'media="(min-width: 37.5em)"' in preloads[1]


def test_the_script_asks_for_a_calm_top():
    script = (Path(django_settings.BASE_DIR) / "scripts" / "home_pictures.py").read_text("utf-8")
    assert "need a calm top area, because the words go there" in script
