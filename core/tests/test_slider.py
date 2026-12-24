"""The banner slider script (static/js/slider.js) and its CSS, from the approved slider design.

The slider was tested by the designer in a real browser; these checks keep its timings, limits
and safety rules from changing by accident. Its markup is tested in test_home.py.
"""

import re
from pathlib import Path

import pytest
from django.conf import settings

STATIC = Path(settings.BASE_DIR) / "static"


def read(name):
    return (STATIC / name).read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def js():
    return read("js/slider.js")


@pytest.fixture(scope="module")
def css():
    return read("css/home.css")


def test_only_runs_with_two_or_more_slides(js):
    assert "if (n < 2 || !track || !controls || !say) return;" in js
    # The controls are hidden in the HTML and shown only by the script.
    assert "controls.hidden = false;" in js


def test_door_timings(js):
    assert "duration: 950," in js and 'easing: "cubic-bezier(.65,0,.15,1)"' in js
    assert "[{ scale: 1.1 }, { scale: 1 }]" in js and "duration: 1400," in js
    # The new picture is decoded first, waiting at most 1.2 s.
    assert "img.decode()" in js and "window.setTimeout(ok, 1200);" in js


def test_drag_rules(js):
    # A drag starts after 8 px sideways, and only when more sideways than up or down.
    assert "Math.abs(dx) < 8 || Math.abs(dx) < Math.abs(event.clientY - drag.y)" in js
    # 18% of the width, or a quick flick, changes the slide.
    assert "d.p > 0.18 || flick" in js
    assert "> 0.45 && Math.abs(d.dx) > 30" in js
    assert "duration: 200 + 350 * (open ? 1 - d.p : d.p)," in js
    # Pulling left opens the next slide from the right; pulling right the previous one.
    assert "var dir = dx < 0 ? 1 : -1;" in js
    assert '"inset(0 0 0 " + (1 - p) * 100 + "%)"' in js
    # No link click after a drag, no dragged picture, pointer capture during the drag.
    assert re.search(r'track\.addEventListener\(\s*"click",.*?if \(busy\).*?true\s*\)', js, re.S)
    assert 'track.addEventListener("dragstart"' in js
    assert "track.setPointerCapture(drag.id);" in js


def test_clock_and_what_holds_it(js, css):
    assert "hero-fill 6.5s linear both" in css
    assert ".js .hero:not(.is-still) .hero__mark.is-now i::before" in css
    assert (
        ".js .hero.is-holding .hero__mark.is-now i::before { animation-play-state: paused; }" in css
    )
    assert 'if (event.animationName === "hero-fill") step(1);' in js
    for hold in ('holding("drag"', 'holding("mouse"', 'holding("focus"', 'holding("tab"'):
        assert hold in js, hold
    assert 'holding("away", !entries[0].isIntersecting);' in js
    assert "{ threshold: 0.25 }" in js
    # Keyboard focus only (not a mouse click) holds the clock.
    assert 'event.target.matches(":focus-visible")' in js


def test_access(js):
    assert "slide.inert = i !== at;" in js
    assert 'setAttribute("aria-current"' in js
    assert 'event.key === "ArrowRight"' in js and 'event.key === "ArrowLeft"' in js
    # Screen readers hear only changes the visitor makes: announce() runs for byHand and drags.
    assert js.count("announce(") == 3  # the function, go(byHand) and a drag
    assert "if (byHand) announce(to);" in js
    assert "step(1);" in js  # the clock's step passes no byHand
    assert '"Pause slides"' in js and '"Play slides"' in js


def test_reduced_motion_has_no_automatic_change_and_no_door(js, css):
    assert 'window.matchMedia("(prefers-reduced-motion: reduce)").matches' in js
    assert "still(calm);" in js
    assert "if (calm) {\n          settle(to);" in js
    # The filling clock is a motion rule, so with reduced motion nothing fills or moves on.
    motion = css[css.index("@media screen and (prefers-reduced-motion: no-preference) {") :]
    assert "hero-fill 6.5s" in motion


def test_later_slides_load_after_the_page(js):
    assert 'img.loading = "eager";' in js
    assert 'window.addEventListener("load", loadAll);' in js


def test_sizes_and_controls_css(css):
    assert "touch-action: pan-y;" in css
    assert "width: 2.625rem;\n  height: 2.625rem;" in css  # 42 px
    assert ".hero__round { width: 2.25rem; height: 2.25rem; }" in css  # 36 px up to 900 px
    assert '.hero__round::before { content: ""; position: absolute; inset: -6px; }' in css
    assert (
        "linear-gradient(to top, rgb(20 36 52 / 0.88), rgb(20 36 52 / 0.66) 48%, transparent)"
        in css
    )
    assert ".hero__mark span { display: none; }" in css  # short names only from 901 px
    assert ".hero.is-dragging { user-select: none; }" in css
    assert ".hero img { -webkit-user-drag: none; user-select: none; }" in css
    assert ".hero__controls[hidden] { display: none; }" in css


def test_one_row_header_pushes_the_3d_link_right():
    base = read("css/base.css")
    assert ".site-header.is-small .planner-link { margin-left: auto; }" in base
