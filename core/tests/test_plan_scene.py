"""The scroll-driven 3D scene (docs/DESIGN.md section 8.1.1) of the home page, Home interior, its
room pages and About: the stages, the figures from calculate_gst, each page's room, link and
pictures, standing still without JavaScript or with reduced motion, and the plain band without
prices on production. tools/layout_check.py scrolls to each stage in a real browser."""

import re
from decimal import Decimal

import pytest

from content import interiors
from core import home_pictures, plan_scene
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
    return " ".join(read("js/plan-scene.js").split())


# ---------- The figures ----------


def expected(room, stage):
    """GST and total of the lines on show at a stage, worked out here on their own."""
    lines = [line for line in plan_scene.sample_estimate(room)["lines"] if line["stage"] <= stage]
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
    figures = [expected("any", stage) for stage in (1, 2, 3, 4)]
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
        for media, selector, body in css_rules(read("css/plan-scene.css"))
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
    js = scene_js()
    assert "if (!scene || !motion || !motion.ok) return;" in js
    # Nor when motion.js failed, which takes .motion away.
    assert 'if (!document.documentElement.classList.contains("motion")) return;' in js
    assert "motion.fail(error);" in js
    # Only .motion, inside the reduced-motion guard, hides or shortens anything.
    for media, selector, body in css_rules(read("css/plan-scene.css")):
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


def test_theme_colours_and_an_amber_line_over_the_total():
    rules = {}
    for media, selector, body in css_rules(read("css/plan-scene.css")):
        if not media:
            rules[selector] = rules.get(selector, "") + body
    assert "background: var(--plan-ground);" in rules[".plan3d"]
    assert "background: var(--plan-card);" in rules[".scene__estimate"]
    night, navy = rules[".plan3d--night"], rules[".plan3d--navy"]
    assert "--plan-ground: var(--color-night);" in rules[".plan3d--night.scene"]
    assert "--plan-card: var(--color-night-raised);" in night
    assert "--plan-ground: var(--color-navy);" in navy and "--plan-card: var(--color-deep);" in navy
    total = rules[".scene__estimate dl > .scene__total"]
    assert "border-top: 1.5px solid var(--color-amber);" in total
    assert "stroke: var(--color-amber);" in rules[".scene__size path"]
    assert "background: var(--color-amber);" in rules[".scene .plan3d__steps li::after"]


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


def test_text_passes_on_the_navy_theme():
    from core.tests.test_contrast import TEXT, contrast, read_colours

    colours = read_colours()
    for text in ("white", "navy-link"):
        for ground in ("navy", "deep"):
            assert contrast(colours[text], colours[ground]) >= TEXT


# ---------- The other pages ----------

ROOM_PAGES = {
    "/home-interior/kitchen/": ("kitchen", "kitchen"),
    "/home-interior/bedroom/": ("bedroom", "bedroom"),
    "/home-interior/dining/": ("dining", "dining room"),
    "/home-interior/living-room/": ("living", "living room"),
}
ANY_PAGES = ("/home-interior/", "/about/")
NAVY_PAGES = (*ANY_PAGES, *ROOM_PAGES)


def plan_of(client, path):
    response = client.get(path)
    assert response.status_code == 200
    html = response.content.decode()
    assert html.count('id="plan"') == 1
    return section(html, 'id="plan"'), html


def give_room_pictures(monkeypatch, room, sources):
    """The room's own slots filled with these sources, on top of what is there now."""
    rows = dict(home_pictures.manifest())
    general = rows["3d-step-1"]
    for slot, source in zip(home_pictures.scene_slots(room), sources, strict=True):
        if source:
            rows[slot] = general | {"source": source}
    monkeypatch.setattr(home_pictures, "manifest", lambda: rows)


def pictures_in(band):
    """The scene's slots, in order, from the picture files on the page."""
    return re.findall(r'src="[^"]*/(3d-[a-z0-9-]+?)-desktop-1400\.webp"', band)


GENERAL = [f"3d-step-{n}" for n in (1, 2, 3, 4)]
OWN_SETS = ("kitchen", "bedroom", "dining")  # the rooms with pictures of their own
LIVING = "/home-interior/living-room/"  # its own set is the general one
PATH = {key: path for path, (key, _) in ROOM_PAGES.items()}
NOUN = dict(ROOM_PAGES.values())


@pytest.fixture
def no_room_sets(monkeypatch):
    """No room has pictures of its own yet, whatever is in the manifest."""
    rows = {k: v for k, v in home_pictures.manifest().items() if not home_pictures.SLOTS[k].room}
    monkeypatch.setattr(home_pictures, "manifest", lambda: rows)


@pytest.mark.django_db
def test_every_page_uses_the_one_scene_and_only_once(client):
    for path in ("/", *NAVY_PAGES):
        html = client.get(path).content.decode()
        assert html.count(" data-scene>") == 1, path
        assert html.count("css/plan-scene.css") == html.count("js/plan-scene.js") == 1, path
        scripts = re.findall(r"js/([a-z-]+)\.js", html)
        assert scripts.index("motion") < scripts.index("plan-scene"), path
    for path in ("/contact/", "/shop/", "/cart/", "/privacy/"):
        html = client.get(path).content.decode()
        assert "plan-scene" not in html and "data-scene" not in html, path


@pytest.mark.django_db
@pytest.mark.parametrize("enabled", [False, True])
def test_the_link_on_every_page(client, settings, enabled):
    settings.PLANNER_ENABLED = enabled
    for path in ANY_PAGES:
        band, _ = plan_of(client, path)
        form = "#enquiry" if path == "/home-interior/" else "/home-interior/#enquiry"
        button = ("/planner/", "Start designing") if enabled else (form, "Plan your room with us")
        assert '<a class="btn btn--primary" href="{}">{}</a>'.format(*button) in band, path
        rooms = re.findall(r'<li><a href="([^"]+)">([^<]+)</a>', band)
        keys = ["kitchen", "bedroom", "dining", "living"]
        assert [url for url, _ in rooms] == [f"/planner/?room={k}" for k in keys] * enabled
        assert ("Opening soon" in band) is not enabled
        assert 'id="plan-title">Plan your room in 3D before you visit</h2>' in band
    for path, (key, noun) in ROOM_PAGES.items():
        band, _ = plan_of(client, path)
        button = (
            (f"/planner/?room={key}", f"Start a {noun} plan")
            if enabled
            else ("#enquiry", "Plan your room with us")
        )
        assert '<a class="btn btn--primary" href="{}">{}</a>'.format(*button) in band, path
        assert "plan3d__rooms" not in band and ("Opening soon" in band) is not enabled


@pytest.mark.django_db
def test_general_pictures_words_and_estimate_until_a_room_has_its_own(client, no_room_sets):
    home = band_of(client)
    figures = r"<dd data-scene-(?:gst|total)[^>]*>[^<]*</dd>"
    for path in NAVY_PAGES:
        band, _ = plan_of(client, path)
        assert "plan3d--navy surface-navy scene" in band
        assert pictures_in(band) == GENERAL, path
        assert steps_in(band) == STEPS
        assert "<h3>Sample estimate</h3>" in band and "Sample picture" in band
        assert re.findall(figures, band) == re.findall(figures, home) != []
        assert "4.4 m" in band
        if path in ROOM_PAGES:
            noun = "living room" if path == LIVING else "room"
            assert f'id="plan-title">Plan your {noun} in 3D</h2>' in band


@pytest.mark.django_db
@pytest.mark.parametrize(("path", "room"), ROOM_PAGES.items())
def test_a_rooms_own_pictures_only_when_all_four_are_there(
    client, monkeypatch, no_room_sets, path, room
):
    key, noun = room
    own = home_pictures.scene_slots(key)
    give_room_pictures(monkeypatch, key, ["sample", "sample", "sample", None])
    assert pictures_in(plan_of(client, path)[0]) == GENERAL
    give_room_pictures(monkeypatch, key, ["sample"] * 4)
    band, _ = plan_of(client, path)
    assert pictures_in(band) == own
    assert f'id="plan-title">Plan your {noun} in 3D</h2>' in band
    assert ("4.4 m" in band) is (key in OWN_SETS)  # the size lines fit their floor too
    # Its own lines, with every stage's figures.
    lines = re.findall(r'<div data-from-stage="(\d)"><dt>([^<]+)</dt>', band)
    assert lines == [(str(li.stage), li.label) for li in plan_scene.ESTIMATES[key]]
    figures = [expected(key, stage) for stage in (1, 2, 3, 4)]
    assert attributes(band, "data-scene-gst", "data-stage") == [inr(gst) for gst, _ in figures]
    assert attributes(band, "data-scene-total", "data-stage") == [inr(t) for _, t in figures]
    values = attributes(band, "data-scene-total", "data-value")
    assert [Decimal(value) for value in values] == [total for _, total in figures]
    assert figures[0][1] < figures[1][1] < figures[2][1] < figures[3][1]
    # The other pages keep the general ones.
    for other in ("/", "/home-interior/", *(p for p in ROOM_PAGES if p != path)):
        html = client.get(other).content.decode()
        assert own[0] not in html, other


@pytest.mark.django_db
@pytest.mark.parametrize("room", OWN_SETS)
def test_a_rooms_page_has_its_own_scene(client, room):
    band, _ = plan_of(client, PATH[room])
    assert pictures_in(band) == home_pictures.scene_slots(room)
    assert f'id="plan-title">Plan your {NOUN[room]} in 3D</h2>' in band
    assert "Sample picture" in band and "<h3>Sample estimate</h3>" in band
    # The general set's size lines, drawn for the same floor, wait with the empty room.
    lines = re.search(r'<svg class="scene__size".*?</svg>', band, re.S).group()
    assert lines == re.search(r'<svg class="scene__size".*?</svg>', band_of(client), re.S).group()
    assert "4.4 m" in lines and "3.8 m" in lines


@pytest.mark.django_db
def test_the_living_room_page_uses_the_general_set_as_its_own(client):
    band, _ = plan_of(client, LIVING)
    assert pictures_in(band) == GENERAL
    assert 'id="plan-title">Plan your living room in 3D</h2>' in band
    assert "Place sofas, storage and tables in your own room size." in band
    assert "4.4 m" in band and "Sample picture" in band
    # The pages for any room keep the general wording and estimate.
    for path in ANY_PAGES:
        general, _ = plan_of(client, path)
        assert pictures_in(general) == GENERAL
        assert "living room in 3D" not in general and "<dt>Curved sofa</dt>" in general
        assert 'id="plan-title">Plan your room in 3D before you visit</h2>' in general
    home = band_of(client)
    assert "Plan your space in 3D</h2>" in home and "<dt>Curved sofa</dt>" in home


@pytest.mark.django_db
def test_the_living_rooms_real_pictures_on_production(client, settings, monkeypatch):
    settings.SHOW_SAMPLE_CONTENT = False
    set_rows(monkeypatch, **REAL)
    band, _ = plan_of(client, LIVING)
    assert pictures_in(band) == GENERAL and "Plan your living room in 3D" in band
    assert "₹" not in band and "Sample" not in band


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("room", "wanted", "gst", "totals"),
    [
        (
            "kitchen",
            [
                ("2", "Base cabinets (L-shape)", "₹72,000"),
                ("2", "Worktop", "₹28,500"),
                ("2", "Tall unit", "₹24,000"),
                ("3", "Wall cabinets and shelves", "₹34,000"),
                ("3", "Chimney hood", "₹16,500"),
                ("4", "Island with three stools", "₹45,000"),
            ],
            ["₹0", "₹22,410", "₹31,500", "₹39,600"],  # the empty room has no lines
            ["0", "146910", "206500", "259600"],
        ),
        (
            "bedroom",
            [
                ("2", "Queen bed with headboard", "₹38,500"),
                ("2", "Bedside tables (pair)", "₹12,000"),
                ("3", "Three-door wardrobe", "₹42,000"),
                ("4", "Rug", "₹8,500"),
                ("4", "Bedside lamps (pair)", "₹4,800"),
                ("4", "Bench", "₹9,200"),
            ],
            ["₹0", "₹9,090", "₹16,650", "₹20,700"],
            ["0", "59590", "109150", "135700"],
        ),
        (
            "dining",
            [
                ("2", "Six-seater dining table", "₹36,000"),
                ("2", "Dining chairs (set of 6)", "₹33,000"),
                ("3", "Sideboard", "₹24,500"),
                ("4", "Rug", "₹8,500"),
                ("4", "Pendant lights (pair)", "₹6,500"),
            ],
            ["₹0", "₹12,420", "₹16,830", "₹19,530"],
            ["0", "81420", "110330", "128030"],
        ),
        (
            "living",
            [
                ("2", "Sofa and rug", "₹42,000"),
                ("3", "Lounge chair", "₹9,500"),
                ("3", "Coffee table", "₹6,500"),
                ("4", "Shelf, sideboard, lamp", "₹21,500"),
            ],
            ["₹0", "₹7,560", "₹10,440", "₹14,310"],
            ["0", "49560", "68440", "93810"],  # as on the home page
        ),
    ],
)
def test_a_rooms_estimate_follows_its_pictures(client, room, wanted, gst, totals):
    band, _ = plan_of(client, PATH[room])
    lines = re.findall(r'<div data-from-stage="(\d)"><dt>([^<]+)</dt><dd>([^<]+)</dd>', band)
    assert lines == wanted
    assert attributes(band, "data-scene-gst", "data-stage") == gst
    assert attributes(band, "data-scene-total", "data-value") == totals
    assert [expected(room, n) for n in (1, 2, 3, 4)] == [
        (Decimal(g[1:].replace(",", "")), Decimal(t)) for g, t in zip(gst, totals, strict=True)
    ]
    # More than four lines: the wider, closer card.
    assert ("scene__estimate--long" in band) is (len(wanted) > 4)
    assert "scene__estimate--long" not in band_of(client)


@pytest.mark.parametrize("room", OWN_SETS)
def test_a_rooms_pictures_lie_over_the_general_room(room):
    """Same size, clear background and outline, so the 4.4 m x 3.8 m lines fit (SIZED)."""
    from PIL import Image

    def outline(slot):
        name = home_pictures.file_name(slot, "desktop", 1400, "webp")
        with Image.open(home_pictures.DIRECTORY / name) as image:
            assert image.size == (1400, 1200)
            alpha = image.convert("RGBA").getchannel("A")
        assert alpha.getpixel((2, 2)) == 0, name
        return alpha.point(lambda value: 255 if value > 127 else 0).getbbox()

    general = outline("3d-step-1")
    assert plan_scene.SIZED == ("any", *OWN_SETS)
    for slot in home_pictures.scene_slots(room):
        assert home_pictures.manifest()[slot]["source"] == "sample"
        assert all(abs(a - b) <= 2 for a, b in zip(outline(slot), general, strict=True)), slot


@pytest.mark.django_db
@pytest.mark.parametrize("room", [*OWN_SETS, "living"])
def test_a_rooms_page_stays_within_the_weight_limits(client, room):
    """Every picture of the page after a full scroll, in the files a browser takes: AVIF where
    there is one, on a phone (390 px, 3x) and a desktop (1440 px)."""
    from scripts.home_pictures import DIRECTORY, LIMIT_KB

    static = DIRECTORY.parent.parent
    html = client.get(PATH[room]).content.decode()
    html = re.sub(r'<img class="viewer__picture".*?>', "", html)  # only in the opened viewer
    shares = {"phone": (390, 3), "desktop": (1440, 1)}
    for screen, (width, density) in shares.items():
        files = set()
        for source, image in re.findall(
            r'(?:<source type="image/avif" srcset="([^"]+)"[^>]*>\s*)?<img([^>]*)>', html
        ):
            srcset = source or "".join(re.findall(r'srcset="([^"]+)"', image))
            if not srcset:
                files.add(re.search(r'src="/static/([^"]+)"', image).group(1))
                continue
            sizes = re.search(r'sizes="([^"]+)"', image).group(1)
            needed = shown(sizes, width) * density
            made = [(int(w), f) for f, w in re.findall(r"/static/(\S+) (\d+)w", srcset)]
            made.sort()
            files.add(next((f for w, f in made if w >= needed), made[-1][1]))
        prefix = f"3d-{room}-step-" if room in OWN_SETS else "3d-step-"
        scene = [name for name in files if prefix in name]
        assert len(scene) == 4
        if screen == "phone" and room in OWN_SETS:  # not the largest file
            assert all("-1200.avif" in name for name in scene)
        weight = sum((static / name).stat().st_size for name in files) / 1000
        print(f"{room}, {screen}: {weight:.0f} KB of {LIMIT_KB[screen]} KB")
        assert weight <= LIMIT_KB[screen], screen


def shown(sizes, width):
    """The px that a sizes attribute gives at this screen width."""
    for part in re.split(r",\s*(?![^(]*\))", sizes):
        query = re.match(r"\(max-width: ([\d.]+)em\)\s*", part)
        if query and width > float(query.group(1)) * 16:
            continue
        lengths = re.findall(r"([\d.]+)(vw|px)", part[query.end() :] if query else part)
        return min(float(n) * (width / 100 if unit == "vw" else 1) for n, unit in lengths)


def test_lines_of_one_stage_follow_one_another():
    js = scene_js()
    assert "turn = same ? turn + 1 : 0;" in js
    assert 'if (turn) line.style.setProperty("--d", turn * 0.2 + "s");' in js


def test_every_rooms_estimate_grows_at_each_stage():
    assert set(plan_scene.ESTIMATES) == {"any", *home_pictures.SCENE_ROOMS}
    assert set(home_pictures.SCENE_ROOMS) == {room["key"] for room in interiors.ROOMS}
    figures = [
        [(line.amount, line.stage) for line in plan_scene.ESTIMATES[k]] for k in ("living", "any")
    ]
    assert figures[0] == figures[1]  # the same pictures
    for room, lines in plan_scene.ESTIMATES.items():
        assert {line.stage for line in lines} == {2, 3, 4}, room


@pytest.mark.django_db
@pytest.mark.parametrize("enabled", [False, True])
def test_production_has_the_plain_navy_band_without_prices(client, settings, enabled):
    settings.SHOW_SAMPLE_CONTENT = False
    settings.PLANNER_ENABLED = enabled
    for path in ("/home-interior/", *ROOM_PAGES):
        band, html = plan_of(client, path)
        assert steps_in(band) == STEPS and "plan3d--navy" in band
        assert "css/plan-scene.css" in html and "js/plan-scene.js" not in html
        for gone in ("data-scene", "scene__", "<img", "<template", "₹", "Sample"):
            assert gone not in band, (path, gone)


@pytest.mark.django_db
def test_production_uses_a_rooms_real_pictures_only_when_all_are_real(
    client, settings, monkeypatch
):
    settings.SHOW_SAMPLE_CONTENT = False
    kitchen = "/home-interior/kitchen/"
    give_room_pictures(monkeypatch, "kitchen", ["qnc", "qnc", "qnc", "sample"])
    assert "data-scene" not in plan_of(client, kitchen)[0]
    # The general set is real, the room's is not: the general one.
    set_rows(monkeypatch, **REAL)
    assert pictures_in(plan_of(client, kitchen)[0]) == GENERAL
    give_room_pictures(monkeypatch, "kitchen", ["qnc"] * 4)
    band, _ = plan_of(client, kitchen)
    assert pictures_in(band) == home_pictures.scene_slots("kitchen")
    for gone in ("₹", "scene__estimate", "Sample"):
        assert gone not in band, gone
