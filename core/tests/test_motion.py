"""The fixed header and the shared motion (docs/DESIGN.md "Motion"): the header on every page,
what loads where, and the safety rules (nothing hidden without JavaScript or with reduced
motion, and only transform, opacity and clip-path move)."""

import re
from pathlib import Path

import pytest
from django.conf import settings as django_settings

from core.tests.test_home import get_home
from core.tests.test_ui import LINKED_PAGES

STATIC = Path(django_settings.BASE_DIR) / "static"


def read(path):
    return (STATIC / path).read_text(encoding="utf-8")


def css_rules(css):
    """Yield (media conditions, selector, declarations) for every rule in a stylesheet."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)

    def walk(text, media):
        position = 0
        while True:
            start = text.find("{", position)
            if start == -1:
                return
            head = text[position:start].strip()
            depth, end = 1, start + 1
            while depth:
                depth += {"{": 1, "}": -1}.get(text[end], 0)
                end += 1
            body = text[start + 1 : end - 1]
            if head.startswith("@media"):
                yield from walk(body, [*media, head])
            elif not head.startswith("@"):
                yield media, head, body
            position = end

    yield from walk(css, [])


# ---------- Fixed header ----------


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/", *LINKED_PAGES.values(), "/no-such-page/"])
def test_every_page_has_the_fixed_header(client, path):
    html = client.get(path, follow=True).content.decode()  # /account/ goes to log in first
    assert html.count("data-header-fixed") == 1
    assert (
        '<div class="site-header-space"></div>\n'
        '<header class="site-header site-header--fixed" data-header-fixed>'
    ) in html
    assert "js/site.js" in html


@pytest.mark.django_db
def test_header_keeps_menu_drawer_search_and_cart(client):
    html = client.get("/about/").content.decode()
    header = html[html.index("<header") : html.index("</header>")]
    for part in [
        "data-drawer-open",
        'aria-controls="site-drawer"',
        'aria-controls="site-search"',
        'id="site-search"',
        '<nav class="site-nav" aria-label="Main">',
        '<dialog class="drawer" id="site-drawer"',
        'class="site-header__cart"',
    ]:
        assert part in header, part
    # The menu row sits inside the header's one grid, after the cart (its keyboard order).
    bar = header[header.index('class="site-header__bar') : header.index("<dialog")]
    assert bar.index("site-header__cart") < bar.index('<nav class="site-nav"')


@pytest.mark.django_db
def test_slim_header_is_unchanged(rf):
    from django.template.loader import render_to_string

    html = render_to_string("base_fullscreen.html", request=rf.get("/"))
    assert '<header class="site-header site-header--slim">' in html
    assert "data-header-fixed" not in html
    assert "site-header-space" not in html


@pytest.mark.django_db
def test_ui_samples_stand_still_and_one_shows_the_small_header(client, settings):
    settings.DEBUG = True
    html = client.get("/ui/").content.decode()
    assert html.count("data-header-fixed") == 1  # The page's own header only.
    assert '<header class="site-header is-small">' in html


def test_header_sizes_and_page_jumps():
    tokens = read("css/tokens.css")
    assert "--header-small-height: 4rem;" in tokens
    assert "--header-space: calc(var(--header-height) + 3.375rem + 1px);" in tokens
    assert "--header-fixed-height: var(--header-small-height);" in tokens
    base = read("css/base.css")
    assert "html.js { scroll-padding-top: var(--header-fixed-height); }" in base
    assert ".js .site-header--fixed { position: fixed;" in base
    assert ".js .site-header-space { height: var(--header-space); }" in base
    # The slim header (3D editor page) keeps its own height.
    assert "--header-slim-height: 3.5rem;" in tokens


def test_site_js_shrinks_the_header_with_two_points():
    js = read("js/site.js")
    assert "var next = small ? y > 50 : y > 150;" in js
    assert 'header.classList.toggle("is-small", small);' in js
    assert 'querySelectorAll("[data-header-fixed]").forEach(setUpFixedHeader)' in js
    # Typing in the search box when the header shrinks keeps the box on screen.
    assert "setSearchOpen(form, searchButton, true);" in js


# ---------- What loads where ----------


@pytest.mark.django_db
def test_home_js_loads_on_the_home_page_only(client, settings):
    settings.DEBUG = True
    assert '<script src="/static/js/home.js" defer></script>' in get_home(client)
    for path in ["/about/", "/shop/", "/ui/"]:
        assert "/static/js/home.js" not in client.get(path).content.decode(), path


def test_larger_text_leaves_the_one_row_header_room_for_the_cart_count():
    """Each cap is the normal size, so nothing changes at 100% text (tools/layout_check.py
    measures the header with a full cart on every page)."""
    query = "@media (min-width: 68.75em) and (max-width: 95.9375em)"
    caps = {s: b for m, s, b in css_rules(read("css/base.css")) if m == [query]}
    assert "min(7.5rem, 120px)" in caps[".site-header.is-small .site-header__logo"]
    assert "min(1.5rem, 24px)" in caps[".site-header.is-small .mega-toggle"]
    account = caps[".site-header.is-small .site-header__account"]
    assert "min(var(--text-md), 1.3vw)" in account
    assert sum("min(1.375rem, 22px)" in body for body in caps.values()) == 1


# ---------- Safety ----------


def test_motion_needs_javascript_and_no_reduced_motion():
    shared = read("js/motion.js")
    assert '!window.matchMedia("(prefers-reduced-motion: reduce)").matches &&' in shared
    assert '"IntersectionObserver" in window;' in shared
    # If anything fails, .motion goes, so everything shows.
    assert 'root.classList.remove("motion", "motion-setup");' in shared
    js = read("js/home.js")
    assert "if (!motion || !motion.ok) return;" in js
    assert "motion.fail(error);" in js

    hiding = re.compile(
        r"opacity:\s*0[;\s]|opacity:\s*0$|clip-path:\s*inset\(0 (100%|0 0 100%)|-101%"
        r"|position:\s*sticky|320vh|animation:\s*rise"
    )
    found = 0
    for media, selector, body in css_rules(
        "".join(read(f"css/{n}.css") for n in ("home", "home-night", "motion", "plan-scene"))
    ):
        if not hiding.search(body) or any(m.startswith("@keyframes") for m in media):
            continue
        found += 1
        assert media, selector
        assert media[0].startswith("@media screen and (prefers-reduced-motion: no-preference)")
        for part in re.split(r",(?![^()]*\))", selector):
            part = part.strip()
            assert part.startswith(".motion "), part
    assert found >= 4


LOGO_EXCEPTION = ".site-header--fixed .site-header__logo"


def test_animations_use_only_transform_opacity_and_clip_path():
    allowed = {"transform", "opacity", "clip-path"}
    names = ["tokens.css", "base.css", "components.css", "home.css", "home-night.css"]
    for name in [*names, "plan-scene.css"]:
        css = read(f"css/{name}")
        for _media, selector, body in css_rules(css):
            for value in re.findall(r"(?<![-\w])transition\s*:\s*([^;}]+)", body):
                for item in re.split(r",(?![^()]*\))", value):
                    prop = item.split()[0]
                    if selector == LOGO_EXCEPTION:
                        # The one exception (DESIGN.md "Motion"): the fixed header's logo.
                        assert item.strip() == "width 0.25s", item
                        continue
                    assert prop in allowed | {"none"}, (name, selector, value)
        plain = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        for body in re.findall(r"@keyframes [\w-]+ \{(.*?)\}\s*\}", plain, re.S):
            for prop in re.findall(r"([\w-]+)\s*:", body):
                assert prop in allowed, (name, body)


def test_logo_width_eases_only_in_the_fixed_header():
    rules = [r for r in css_rules(read("css/base.css")) if "width 0.25s" in r[2]]
    assert len(rules) == 1
    media, selector, _ = rules[0]
    assert selector == LOGO_EXCEPTION
    assert media == ["@media (min-width: 56.3125em)"]


def small_header_rules():
    rules = {}
    for media, selector, body in css_rules(read("css/base.css")):
        if ".is-small" in selector:
            key = (media[-1] if media else "", selector)
            rules[key] = rules.get(key, "") + body
    return rules


def test_one_row_header_shows_the_links_from_1100_px():
    rules = small_header_rules()
    desktop, links, wide = (
        "@media (min-width: 56.3125em)",
        "@media (min-width: 68.75em)",  # 1100 px
        "@media (min-width: 77.5em)",  # 1240 px
    )
    media = {m for m, _ in rules}
    assert {desktop, links, wide} <= media | {""}, media
    # 901 to 1099 px: the menu button, not the links.
    assert "display: none" in rules[(desktop, ".site-header.is-small .site-nav__list")]
    # From 1100 px: the links in one row, the design's gap, no menu button.
    # (Gaps measured with Archivo so seven short links fit at 1100 px: test_mega_menu.py.)
    assert (
        "display: flex; flex-wrap: nowrap; gap: 0 clamp(8px, 1vw, 30px)"
        in rules[(links, ".site-header.is-small .site-nav__list")]
    )
    assert "display: none" in rules[(links, ".js .site-header.is-small .site-header__menu-button")]
    # 15 px links below 1240 px, 16 px and "Log in" from 1240 px.
    # Large text grows only as far as the row has room.
    small_links = ".site-header.is-small .site-nav__link,\n  .site-header.is-small .planner-link"
    assert "font-size: 15px" in rules[(desktop, small_links)]
    assert "font-size: min(var(--text-md), 1.3vw)" in rules[(wide, small_links)]
    assert (
        "position: static"
        in rules[(wide, ".site-header.is-small .site-header__account .site-header__label")]
    )
    for old in ["84em", "90em"]:
        assert old not in read("css/base.css")


def test_one_row_header_takes_no_more_room_than_the_design():
    rules = small_header_rules()
    desktop = "@media (min-width: 56.3125em)"
    assert "column-gap: 16px" in rules[(desktop, ".site-header.is-small .site-header__bar")]
    nav = rules[(desktop, ".site-header.is-small .site-nav")]
    assert "gap: 0 clamp(8px, 1vw, 30px)" in nav
    assert "margin-inline: calc(clamp(16px, 3vw, 44px) - 16px)" in nav
    assert "white-space: nowrap" in nav
    icons = rules[
        (
            desktop,
            ".site-header.is-small .site-header__search-button,\n"
            "  .site-header.is-small .site-header__account,\n"
            "  .site-header.is-small .site-header__cart",
        )
    ]
    assert "min-width: 0; margin-left: 0" in icons


# ---------- Picture doors ----------


def test_door_pictures_load_one_screen_early():
    js = read("js/motion.js")
    assert 'img.loading = "eager";' in js
    assert 'rootMargin: "100% 0px" }' in js
    assert 'if (element.classList.contains("motion-door")) early.observe(element);' in js


def test_doors_open_when_the_picture_is_decoded_or_after_1_5_seconds():
    js = read("js/motion.js")
    assert "return Promise.race([" in js
    assert "img.decode().catch(function () {})" in js
    assert "window.setTimeout(resolve, 1500);" in js
    assert "ready(element).then(open);" in js
    # Other parts open at once.
    assert js.index("ready(element).then(open);") < js.index("open();", js.index("} else {"))


def test_doors_start_only_when_really_on_screen():
    js = read("js/motion.js")
    assert "if (!entry.isIntersecting || !onScreen(element)) return;" in js
    assert "return box.bottom > 0 && box.top < window.innerHeight;" in js
    # The held section's height is in place before anything is watched.
    assert js.index('root.classList.add("motion", "motion-setup");') < js.index(
        "seen.observe(element);"
    )


def test_door_timings_match_the_design():
    css = read("css/motion.css")
    assert "clip-path 0.9s cubic-bezier(0.65, 0, 0.15, 1) var(--d, 0s)" in css
    assert "transform 1.3s cubic-bezier(0.2, 0.7, 0.2, 1) var(--d, 0s)" in css
    # The home page has its own soft fades, and no doors.
    assert "motion-door" not in read("js/home.js")


def test_no_animation_library():
    for name in ["home.js", "plan-scene.js", "slider.js", "site.js", "motion.js", "shop.js"]:
        js = read(f"js/{name}")
        assert "import " not in js and "require(" not in js, name
    base = (Path(django_settings.BASE_DIR) / "templates" / "base.html").read_text()
    # The js class switch, site.js, and account.js (the log in pop-up, logged-out visitors).
    assert base.count("<script") == 3


# ---------- The home page's fades (home.js, home-night.css) ----------


def test_home_marks_have_their_styles_and_the_opening_never_hides():
    js = read("js/home.js")
    marks = re.findall(r'motion\.mark\("([^"]+)", "([^"]*)", ([\d.]+), (\d)\);', js)
    assert len(marks) == js.count("motion.mark(") >= 7
    assert {name for _, name, _, _ in marks} == {"night-zoom", "night-fade", "plan3d-fade"}
    for selector, name, _, _ in marks:
        if name != "night-zoom":
            assert "opening" not in selector and "path" not in selector, selector
    assert js.rindex("motion.mark(") < js.index("motion.start();")
    css = " ".join(read("css/home-night.css").split())
    assert ".motion .night-fade { opacity: 0; transition: opacity 0.8s ease var(--d, 0s); }" in css
    assert ".motion .night-fade.is-in { opacity: 1; }" in css
    # The slow zoom moves the picture and never hides it.
    assert ".motion .night-zoom .pic { transition: transform 10s" in css
    assert ".motion .night-zoom.is-in .pic { transform: scale(1.06); }" in css


def test_every_movement_on_the_home_page_is_guarded():
    """Without the guard a visitor who asked for less movement would still see it."""
    for media, selector, body in css_rules(read("css/home-night.css") + read("css/plan-scene.css")):
        if re.search(r"(?<![-\w])(transition|animation)\s*:", body):
            assert media == ["@media screen and (prefers-reduced-motion: no-preference)"], selector


def test_one_row_header_pushes_the_3d_link_right():
    assert ".site-header.is-small .planner-link { margin-left: auto; }" in read("css/base.css")


# ---------- Shared motion (motion.js and motion.css) ----------


def test_shared_engine_keeps_the_old_steps():
    js = read("js/motion.js")
    assert 'element.style.setProperty("--d", ((index % perRow) * delay).toFixed(2) + "s");' in js
    assert '{ threshold: 0.15, rootMargin: "0px 0px -6% 0px" }' in js
    assert "}, 1800);" in js
    # Starting states in one step, with no transition, then watching.
    setup = js.index('root.classList.add("motion", "motion-setup");')
    assert (
        setup
        < js.index("void document.body.offsetWidth;")
        < js.index('root.classList.remove("motion-setup");')
        < js.index("seen.observe(element);")
    )


def test_door_and_set_down_rules_moved_whole():
    rules = {
        selector: " ".join(body.split())
        for media, selector, body in css_rules(read("css/motion.css"))
    }
    assert rules[".motion .motion-door .pic"].startswith("clip-path: inset(0 100% 0 0)")
    assert rules[".motion .motion-door--right .pic"] == "clip-path: inset(0 0 0 100%);"
    assert rules[".motion .motion-door.is-in .pic"] == "clip-path: inset(0); transform: none;"
    assert "opacity: 0;" in rules[".motion .motion-set"]
    assert "transform: translateY(2.25rem);" in rules[".motion .motion-set"]
    assert rules[".motion .motion-set.is-in"] == "opacity: 1; transform: none;"
    assert ".motion-setup *,\n  .motion-setup *::after" in read("css/motion.css")
    for media, _selector, _body in css_rules(read("css/motion.css")):
        assert media == ["@media screen and (prefers-reduced-motion: no-preference)"]
    # Nothing is defined twice.
    home = read("css/home.css")
    assert ".motion-door" not in home and ".motion-set " not in home
    assert ".motion-setup" not in home


@pytest.mark.django_db
def test_home_loads_motion_before_home_js(client):
    html = get_home(client)
    scripts = re.findall(r'<script src="/static/js/([a-z-]+)\.js" defer>', html)
    # The scene last: it runs only once home.js has started the motion.
    assert scripts == ["site", "account", "slider", "reviews", "motion", "home", "plan-scene"]
    assert '<link rel="stylesheet" href="/static/css/motion.css">' in html
    sheets = re.findall(r'<link rel="stylesheet" href="/static/css/([a-z-]+)\.css">', html)
    assert sheets[-4:] == ["home", "motion", "home-night", "plan-scene"]
