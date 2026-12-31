"""The fixed header and the shared motion (docs/DESIGN.md "Motion"): the header on every page,
what loads where, and the safety rules (nothing hidden without JavaScript, with reduced motion
or on the first screen; never a form, price or button; only transform and opacity move).
tools/motion_check.py tries the same rules in a browser."""

import re
from pathlib import Path

import pytest
from django.conf import settings as django_settings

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
@pytest.mark.parametrize(
    "path", ["/", *LINKED_PAGES.values(), "/cart/", "/track/", "/no-such-page/"]
)
def test_every_page_loads_the_one_motion_script_and_stylesheet(client, path):
    html = client.get(path, follow=True).content.decode()
    assert html.count('<link rel="stylesheet" href="/static/css/motion.css">') == 1
    assert html.count('<script src="/static/js/motion.js" defer></script>') == 1
    # Early, so the other scripts (plan-scene.js) find it started.
    assert re.findall(r"js/([a-z-]+)\.js", html)[:2] == ["site", "motion"]


@pytest.mark.django_db
def test_nothing_is_marked_or_hidden_by_the_server(client):
    """The classes that hide come only from the script, so without it everything shows."""
    for path in ("/", "/home-interior/", "/about/", "/contact/", "/shop/", "/cart/", "/track/"):
        html = client.get(path).content.decode()
        for name in ("motion-rise", "motion-zoom", "is-in", 'class="motion'):
            assert name not in html, (path, name)


@pytest.mark.django_db
def test_the_preview_and_the_editor_page_have_no_motion_script(client, settings, rf):
    from django.template.loader import render_to_string

    settings.DEBUG = True
    assert 'src="/static/js/motion.js"' not in client.get("/ui/").content.decode()
    assert "js/motion.js" not in render_to_string("base_fullscreen.html", request=rf.get("/"))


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


SHEETS = sorted(path.name for path in (STATIC / "css").glob("*.css"))
GUARD = "@media screen and (prefers-reduced-motion: no-preference)"


def test_motion_needs_javascript_and_no_reduced_motion():
    js = read("js/motion.js")
    assert '!window.matchMedia("(prefers-reduced-motion: reduce)").matches &&' in js
    assert '"IntersectionObserver" in window;' in js
    assert "if (!ok) return;" in js
    # If anything fails, .motion goes, so everything shows.
    assert 'root.classList.remove("motion");' in js and "fail(error);" in js
    rules = list(css_rules(read("css/motion.css")))
    assert len(rules) >= 5
    for media, selector, _ in rules:
        assert media[0].startswith(GUARD), selector
        for part in re.split(r",(?![^()]*\))", selector):
            # The order's tick starts with the page, before motion.js.
            assert part.strip().startswith((".motion ", ".js .co-done__tick ")), part


def test_one_set_of_rules():
    """One fade-up, one slow zoom, one hover zoom, all in motion.css."""
    rules = {s: " ".join(b.split()) for _, s, b in css_rules(read("css/motion.css"))}
    assert rules[".motion .motion-rise"] == "opacity: 0; transform: translateY(20px);"
    shown = rules[".motion .motion-rise.is-in"]
    assert shown.startswith("opacity: 1; transform: none;")
    assert "opacity 0.8s ease-out var(--d, 0s), transform 0.8s ease-out var(--d, 0s)" in shown
    zoom = rules[".motion .motion-zoom.is-in .pic"]
    assert "transform: scale(1.06); transition: transform 10s" in zoom
    assert [b for s, b in rules.items() if ":hover" in s and ".paths" not in s] == ["scale: 1.04;"]
    js = read("js/motion.js")
    assert "var STEP = 0.07;" in js and "var MOST = 6;" in js  # 60-80 ms apart, at most 6
    for name in SHEETS:
        css = read(f"css/{name}")
        for old in (
            "motion-door",
            "motion-set",
            "night-fade",
            "night-zoom",
            "in-reveal",
            "co-rise",
        ):
            assert old not in css, (name, old)
        if name in ("motion.css", "plan-scene.css"):
            continue
        assert ".motion " not in re.sub(r"/\*.*?\*/", "", css, flags=re.S), name
        assert not re.search(r":hover[^{}]*\.pic[^{}]*\{[^}]*(transform|scale):", css), name


def test_one_observer_shows_each_part_once():
    js = read("js/motion.js")
    assert js.count("new IntersectionObserver(") == 1
    assert "observer.unobserve(part);" in js


def test_the_first_screen_is_never_hidden():
    js = read("js/motion.js")
    # Measured before anything is hidden, and only parts below the screen are kept.
    keep = js.index("part.getBoundingClientRect().top >= window.innerHeight;")
    assert (
        keep < js.index('part.classList.add("motion-rise");') < js.index('classList.add("motion");')
    )
    # Until the visitor does something, a part that comes into view shows at once.
    assert "if (!used) return showAtOnce(other);" in js
    # So does a part that a jump down the page has passed.
    assert "other.getBoundingClientRect().bottom <= 0;" in js
    assert "passed.forEach(showAtOnce);" in js


def revealed():
    """The selectors that motion.js fades up."""
    block = read("js/motion.js").split("var REVEAL = [")[1].split("].join")[0]
    return [part.strip() for text in re.findall(r'"([^"]+)"', block) for part in text.split(",")]


def test_never_a_form_a_price_or_a_button():
    parts = revealed()
    assert len(parts) >= 30
    for part in parts:
        last = part.split()[-1]
        assert not re.search(
            r"form|price|total|btn|button|error|alert|message|card__action|enquiry__card|product__"
            r"|gallery__|buy|filters|toolbar|co-|auth|account|cart",
            last,
        ), part
    js = read("js/motion.js")
    # The light pages fade nothing.
    assert 'var LIGHT = ".cart-body, .checkout-body, .account-body";' in js
    assert "if (!document.body.matches(LIGHT)) {" in js
    # On the product page only what is under the product.
    assert all(
        p.startswith(".product-top ~ .section ") for p in parts if ".rail" in p or ".help" in p
    )
    # The opening of the home page only zooms.
    assert not any("path" in part or "slide" in part for part in parts)


@pytest.mark.django_db
def test_light_pages_have_the_class_that_keeps_them_still(client):
    for path, name in (
        ("/cart/", "cart-body"),
        ("/checkout/", "checkout-body"),
        ("/track/", "checkout-body"),
        ("/accounts/login/", "account-body"),
        ("/accounts/register/", "account-body"),
        ("/accounts/password/reset/", "account-body"),
    ):
        body = re.search(r'<body class="([^"]*)"', client.get(path).content.decode()).group(1)
        assert name in body.split(), path


def test_forms_bars_and_messages_change_at_once():
    for name in ("cart", "checkout", "orders", "account", "interiors"):
        css = re.sub(r"/\*.*?\*/", "", read(f"css/{name}.css"), flags=re.S)
        assert not re.search(r"(?<![-\w])(transition|animation)\s*:|@keyframes", css), name


def test_shop_cards_stay_still_when_filters_sort_or_page_change():
    js = read("js/motion.js")
    assert 'if (key !== "q") changed = true;' in js
    assert 'if (shopStill && part.parentNode.matches(".shop-grid")) return false;' in js
    assert "document.referrer" in js


def test_every_moving_part_exists():
    """A renamed class would quietly stop its motion."""
    folder = Path(django_settings.BASE_DIR) / "templates"
    pages = "".join(path.read_text(encoding="utf-8") for path in folder.rglob("*.html"))
    js = read("js/motion.js")
    lists = js.split("var REVEAL =")[1].split("var LIGHT")[0]
    names = set(re.findall(r"\.([a-z][\w-]+)", re.sub(r"//.*", "", lists))) - {"join", "pic"}
    assert len(names) >= 40
    for name in names:
        assert name in pages, name


LOGO_EXCEPTION = ".site-header--fixed .site-header__logo"


def test_animations_use_only_transform_and_opacity():
    allowed = {"transform", "opacity", "scale", "translate", "visibility", "z-index"}
    for name in SHEETS:
        css = read(f"css/{name}")
        for _media, selector, body in css_rules(css):
            for value in re.findall(r"(?<![-\w])transition\s*:\s*([^;}]+)", body):
                for item in re.split(r",(?![^()]*\))", value):
                    if selector == LOGO_EXCEPTION:
                        # The one exception (DESIGN.md section 13): the fixed header's logo.
                        assert item.strip() == "width 0.25s", item
                        continue
                    assert item.split()[0] in allowed | {"none"}, (name, selector, value)
        plain = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        for body in re.findall(r"@keyframes [\w-]+ \{(.*?)\}\s*\}", plain, re.S):
            for prop in re.findall(r"([\w-]+)\s*:", body):
                if name == "motion.css" and body.strip() == "from { stroke-dashoffset: 40;":
                    continue  # The order's tick draws itself (DESIGN.md section 13).
                assert prop in allowed, (name, body)


def test_the_four_controls_and_status_signals():
    """DESIGN.md section 13, "Four exceptions". tools/motion_check.py tries them."""
    rules = {}
    for media, selector, body in css_rules(read("css/motion.css")):
        rules[" ".join(selector.split())] = (media, " ".join(body.split()))
    # 1. The panels: pointers that hover only, with translate alone.
    panel = next(rules[s] for s in rules if "paths__media--1, .motion" in s)
    assert panel[0] == [f"{GUARD} and (min-width: 43.75em) and (hover: hover) and (pointer: fine)"]
    assert "translate: none;" in panel[1]
    assert all(":focus-within" in s for s in rules if ".path--1:hover" in s)
    # 2 to 4. Each plays once; only the current step's ring goes on.
    once = {
        ".motion :is(.cart-bar, .buy-bar, .in-bar).is-shown": "bar-up 0.2s ease-out",
        ".js .co-done__tick svg": "tick-draw 0.5s ease-out",
        ".motion .co-progress.is-in::after": "line-across 1s ease-out",
        ".motion .co-progress.is-in .co-progress__step.is-done::after": "line-down 0.25s linear",
    }
    for selector, animation in once.items():
        assert rules[selector][0] == [GUARD]
        assert f"animation: {animation}" in rules[selector][1]
    endless = [s for s, (_, body) in rules.items() if "infinite" in body]
    assert endless == [".motion .co-progress__step.is-current .co-progress__mark::after"]
    assert rules[endless[0]][0] == [GUARD]
    # No words, numbers or buttons are hidden for them.
    for selector, (_, body) in rules.items():
        assert "opacity: 0;" not in body or selector == ".motion .motion-rise", selector
    assert 'var STATUS = ".co-progress";' in read("js/motion.js")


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


def test_no_animation_library():
    for name in ["plan-scene.js", "slider.js", "site.js", "motion.js", "shop.js"]:
        js = read(f"js/{name}")
        assert "import " not in js and "require(" not in js, name
    base = (Path(django_settings.BASE_DIR) / "templates" / "base.html").read_text()
    # The js class switch, site.js, motion.js, and account.js (the log in pop-up).
    assert base.count("<script") == 4


def test_every_movement_on_the_home_page_is_guarded():
    """Without the guard a visitor who asked for less movement would still see it."""
    for media, selector, body in css_rules(read("css/home-night.css") + read("css/plan-scene.css")):
        if re.search(r"(?<![-\w])(transition|animation)\s*:", body):
            assert media == ["@media screen and (prefers-reduced-motion: no-preference)"], selector


def test_one_row_header_pushes_the_3d_link_right():
    assert ".site-header.is-small .planner-link { margin-left: auto; }" in read("css/base.css")


# ---------- Shared motion (motion.js and motion.css) ----------
