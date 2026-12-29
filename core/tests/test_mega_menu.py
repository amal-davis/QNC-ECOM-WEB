"""The mega menu (from 1100 px) and the phone drawer (up to 1099 px), S1: the sample menu
data, every link, aria attributes, short names, the script's rules, and that the menu row
fits at 1100 px, measured with Archivo."""

import re
from pathlib import Path

import pytest
from django.conf import settings as django_settings
from PIL import ImageFont

from core import nav_sample
from core.tests.test_ui import fill_settings, parse

STATIC = Path(django_settings.BASE_DIR) / "static"
FONT = STATIC / "fonts" / "archivo" / "archivo-latin-wdth-normal.woff2"

TOP_LABELS = [
    "Steel furniture",
    "Wooden furniture",
    "Sofas",
    "Kids",
    "Accessories",
    "Home interior",
    "Offers",
]
SHORT_VISIBLE = ["Steel", "Wooden", "Sofas", "Kids", "Accessories", "Interiors", "Offers"]
PANELS = ["steel", "wooden", "sofas", "kids", "accessories", "interior"]


def header_of(client, path="/"):
    response = client.get(path)
    assert response.status_code == 200
    html = response.content.decode()
    return html[: html.index("</header>")]


def css():
    return re.sub(r"\s+", " ", (STATIC / "css" / "base.css").read_text())


def site_js():
    return (STATIC / "js" / "site.js").read_text()


# ---------- Menu data ----------


def test_top_links_in_order_with_their_groups():
    menu = nav_sample.get_menu("/#design-3d")
    assert [item["label"] for item in menu] == TOP_LABELS
    groups = {item["key"]: [g["heading"] for g in item["groups"]] for item in menu}
    assert groups == {
        "steel": ["Storage", "Bedroom", "Office"],
        "wooden": ["Living", "Dining", "Bedroom"],
        "sofas": ["By size", "By type", "By material"],
        "kids": [""],
        "accessories": ["Lighting", "Decor", "Soft furnishings"],
        "interior": ["Rooms", "Plan your room"],
        "offers": [],
    }
    steel = menu[0]["groups"][0]["links"]
    assert [link["label"] for link in steel] == [
        "One door almirahs",
        "Two door almirahs",
        "Three door almirahs",
        "Lockers",
        "Racks and shelves",
    ]
    assert steel[0]["url"] == "/shop/steel/one-door-almirahs/"
    pictures = {item["key"]: item["image"]["url"].rsplit("/", 1)[1] for item in menu[:6]}
    assert pictures == {
        "steel": "c_steel.jpg",
        "wooden": "c_wooden.jpg",
        "sofas": "c_sofas.jpg",
        "kids": "c_kids.jpg",
        "accessories": "c_acc.jpg",
        "interior": "kitchen.jpg",
    }
    assert menu[0]["all_label"] == "Shop all steel furniture"
    assert menu[0]["all_url"] == "/shop/steel/"
    assert "image" not in menu[6]  # Offers: a plain link.


def test_interior_panel_follows_the_planner_rule():
    menu = nav_sample.get_menu("/#design-3d")
    plan = {link["label"]: link["url"] for link in menu[5]["groups"][1]["links"]}
    assert plan == {
        "Plan your space in 3D": "/#design-3d",
        "Book a consultation": "/home-interior/#enquiry",
    }
    rooms = [link["url"] for link in menu[5]["groups"][0]["links"]]
    assert rooms == [
        "/home-interior/kitchen/",
        "/home-interior/bedroom/",
        "/home-interior/dining/",
        "/home-interior/living-room/",
    ]


def test_sample_file_is_marked_and_templates_build_no_menu_links():
    assert (
        "SAMPLE MENU DATA"
        in (Path(django_settings.BASE_DIR) / "core" / "nav_sample.py").read_text()
    )
    templates = Path(django_settings.BASE_DIR) / "templates" / "includes"
    for name in ("nav_links.html", "mega_panel.html", "drawer_body.html"):
        body = (templates / name).read_text().split("{% endcomment %}", 1)[1]
        assert "/shop/" not in body and "home-interior" not in body, name


# ---------- Every link ----------


@pytest.mark.django_db
def test_every_menu_link_works(client):
    header = header_of(client)
    links = re.findall(r'<a [^>]*href="(/[^"#]*)', header)
    hrefs = sorted(set(links))
    # 56: the Steel, Wooden and Sofas links go to the same /shop/<category>/ pages as the
    # menus' "All ..." links, and "Book a consultation" to the Home interior page, so each is
    # counted once.
    assert len(hrefs) >= 56
    for href in hrefs:
        assert client.get(href).status_code == 200, href


@pytest.mark.django_db
def test_sub_category_listings_and_room_pages(client):
    # Sub-categories are shop listings now (test_shop.py). Rooms: test_interiors.py.
    for (category, sub), name in nav_sample.subcategories().items():
        response = client.get(f"/shop/{category}/{sub}/")
        assert response.status_code == 200, (category, sub)
        html = response.content.decode()
        assert f"<h1>{name}</h1>" in html, (category, sub)
        assert "catalog/listing.html" in [t.name for t in response.templates]
    for room, name in nav_sample.rooms().items():
        html = client.get(f"/home-interior/{room}/").content.decode()
        assert f'<h1 id="page-title">{name}</h1>' in html, room


@pytest.mark.django_db
@pytest.mark.parametrize(
    "path",
    [
        "/shop/steel/no-such-thing/",
        "/shop/kids/lockers/",
        "/shop/nowhere/beds/",
        "/home-interior/garage/",
    ],
)
def test_unknown_sub_categories_and_rooms_are_404(client, path):
    assert client.get(path).status_code == 404


@pytest.mark.django_db
def test_no_planner_link_while_the_planner_is_off(client, settings):
    settings.PLANNER_ENABLED = False
    for path in ("/", "/about/", "/shop/steel/lockers/"):
        hrefs = parse(client.get(path).content.decode()).hrefs
        assert not [h for h in hrefs if "/planner" in h], path


# ---------- Desktop markup ----------


@pytest.mark.django_db
def test_chevrons_start_closed_and_point_at_hidden_panels(client):
    header = header_of(client)
    toggles = re.findall(
        r'<button class="mega-toggle" type="button" aria-expanded="([^"]+)" '
        r'aria-controls="([^"]+)" data-mega-toggle>',
        header,
    )
    assert [controls for _, controls in toggles] == [f"site-mega-{key}" for key in PANELS]
    assert all(expanded == "false" for expanded, _ in toggles)
    for _, controls in toggles:
        assert f'<div class="mega" id="{controls}" hidden data-mega-panel>' in header
        # The panel follows its chevron, so Tab moves into it.
        assert header.index(f'aria-controls="{controls}"') < header.index(f'id="{controls}"')
    # Offers has no chevron or panel.
    offers = header[header.index('href="/offers/"') :][:200]
    assert "mega-toggle" not in offers


@pytest.mark.django_db
def test_short_names_keep_the_full_name_for_screen_readers(client):
    header = header_of(client)
    nav = header[header.index('<nav class="site-nav"') :]
    shorts = re.findall(r'<span class="nav-short">(.*?)</span></a>', nav)
    visible = [re.sub(r'<span class="visually-hidden">[^<]*</span>', "", s) for s in shorts]
    spoken = [re.sub(r"<[^>]+>", "", s) for s in shorts]
    assert visible == [*SHORT_VISIBLE, "Plan in 3D"]
    assert spoken[0] == "Steel furniture" and spoken[5] == "Home Interiors"
    assert spoken[7] == "Plan your space in 3D"
    assert "title=" not in nav[: nav.index("</nav>")]
    rules = css()
    assert ".nav-short { display: none; }" in rules
    assert ".site-header.is-small .nav-full { display: none; }" in rules
    assert ".site-header.is-small .nav-short { display: inline; }" in rules


def test_panel_style():
    rules = css()
    panel = re.search(r"\.mega \{([^}]*)\}", rules).group(1)
    for part in (
        "position: absolute;",
        "inset: 100% 0 auto;",
        "border-top: 1px solid var(--color-line);",
        "background: var(--color-white);",
        "box-shadow:",
    ):
        assert part in panel, part
    assert "grid-template-columns: minmax(0, 3fr) minmax(0, 1fr);" in rules
    assert ".site-nav__item.is-open > .site-nav__link," in rules
    # 24 x 44 px chevrons, from 1100 px and with JavaScript only.
    toggle = re.search(r"\.mega-toggle \{([^}]*)\}", rules).group(1)
    assert "display: none;" in toggle and "width: 1.5rem;" in toggle
    assert "height: var(--tap-size);" in toggle
    assert (
        "@media (min-width: 68.75em) { /* 1100 px */ .js .mega-toggle { display: inline-flex; }"
        in rules
    )
    # Fade and 8 px slide over 0.2 s, never with reduced motion.
    assert (
        "@media (prefers-reduced-motion: no-preference) { "
        ".mega.is-opening { animation: mega-in 0.2s ease-out; }"
    ) in rules
    assert "@keyframes mega-in { from { opacity: 0; transform: translateY(-0.5rem); } }" in rules
    assert ".mega-shade { position: fixed; inset: 0; z-index: 49;" in rules


def test_full_header_uses_the_drawer_from_901_to_1099_px():
    rules = css()
    block = rules[rules.index("@media (min-width: 56.3125em) and (max-width: 68.6875em) {") :]
    block = block[: block.index("@media (min-width: 68.75em)")]
    assert "html.js { --header-space: var(--header-height); }" in block
    assert (
        ".js .site-header:not(.is-small) .site-header__menu-button { display: inline-flex; }"
        in block
    )
    assert ".js .site-header:not(.is-small) .site-nav { display: none; }" in block


# ---------- The script ----------


def test_script_timings_and_rules():
    js = site_js()
    assert 'window.matchMedia("(min-width: 68.75em)")' in js
    assert "var OPEN_DELAY = 120;" in js and "var CLOSE_DELAY = 250;" in js
    # Moving to another top link switches at once, without closing first.
    assert "if (openMenu) {\n        openPanel(menu);" in js
    # One panel at a time: opening one hides the open one.
    assert "if (openMenu) hidePanel(openMenu);" in js
    # aria-expanded follows the panel.
    assert 'menu.toggle.setAttribute("aria-expanded", "true");' in js
    assert 'menu.toggle.setAttribute("aria-expanded", "false");' in js
    # Escape closes it and returns focus to the chevron.
    assert 'if (event.key !== "Escape" || !openMenu) return;' in js
    assert "if (returnFocus) menu.toggle.focus();" in js
    # The shade closes it; touch: first tap opens, second follows the link.
    assert 'shade.addEventListener("click", function () {\n        closeMenu();' in js
    assert 'if (lastPointer !== "touch" || !wide.matches || openMenu === menu) return;' in js


def test_drawer_script_accordion_and_scroll_lock():
    js = site_js()
    assert "if (other !== button) setAccordion(other, false);" in js
    assert 'document.documentElement.classList.add("has-drawer");' in js
    assert 'document.documentElement.classList.remove("has-drawer");' in js
    assert "html.has-drawer { overflow: hidden; }" in css()


# ---------- Drawer ----------


def tile_links(tiles):
    return re.findall(
        r'<a ([^>]*)>.*?<span class="drawer-tiles__label">(.*?)</span></a>', tiles, re.S
    )


def visible_tile_labels(tiles):
    return [
        re.sub(r'<span class="visually-hidden">[^<]*</span>', "", label)
        for _, label in tile_links(tiles)
    ]


def spoken_tile_names(tiles):
    """The accessible name: aria-label if there is one, otherwise the text, hidden parts too."""
    names = []
    for attrs, label in tile_links(tiles):
        aria = re.search(r'aria-label="([^"]+)"', attrs)
        names.append(aria.group(1) if aria else re.sub(r"<[^>]+>", "", label))
    return names


def drawer_of(html):
    return html[html.index('<dialog class="drawer"') : html.index("</dialog>")]


@pytest.mark.django_db
def test_drawer_accordion_starts_closed(client):
    drawer = drawer_of(client.get("/").content.decode())
    buttons = re.findall(
        r'<button class="drawer-menu__button" type="button" aria-expanded="([^"]+)" '
        r'aria-controls="([^"]+)" data-accordion>([^<]+)<',
        drawer,
    )
    assert [label for _, _, label in buttons] == TOP_LABELS[:6]
    assert all(expanded == "false" for expanded, _, _ in buttons)
    for _, controls, _ in buttons:
        assert f'<div class="drawer-menu__panel" id="{controls}" hidden>' in drawer
    # "Shop all …" comes first in each panel; Offers is a plain link.
    steel = drawer[drawer.index('id="site-acc-steel"') :]
    assert steel.index("Shop all steel furniture") < steel.index("One door almirahs")
    assert '<a class="drawer-menu__link" href="/offers/">Offers</a>' in drawer
    assert "data-accordion-group" in drawer


@pytest.mark.django_db
def test_drawer_tiles_and_contact_links(client, django_capture_on_commit_callbacks):
    drawer = drawer_of(client.get("/").content.decode())
    tiles = drawer[drawer.index('<ul class="drawer-tiles">') : drawer.index("</ul>")]
    assert visible_tile_labels(tiles) == ["Offers", "3D plan", "Account"]
    # No address: no Showroom tile. No phone or WhatsApp: no contact links.
    assert "Showroom" not in tiles
    assert "tel:" not in drawer and "wa.me" not in drawer

    with django_capture_on_commit_callbacks(execute=True):
        fill_settings(
            address_line1="1 Main Road",
            city="Kochi",
            pincode="682001",
            phone="+91 90000 00000",
            whatsapp_number="+91 94000 00000",
        )
    html = client.get("/").content.decode()
    drawer = drawer_of(html)
    tiles = drawer[drawer.index('<ul class="drawer-tiles">') : drawer.index("</ul>")]
    assert visible_tile_labels(tiles) == ["Offers", "3D plan", "Showroom", "Account"]
    assert spoken_tile_names(tiles) == ["Offers", "Plan in 3D", "Visit Showroom", "My Account"]
    assert '<a href="/contact/#visit">' in drawer
    assert 'id="visit"' in client.get("/contact/").content.decode()  # its target
    assert 'href="tel:+919000000000"' in drawer
    assert 'href="https://wa.me/919400000000" rel="noopener">' in drawer


@pytest.mark.django_db
def test_ui_preview_shows_an_open_panel_and_an_open_drawer(client, settings):
    settings.DEBUG = True
    settings.PLANNER_ENABLED = False
    html = client.get("/ui/").content.decode()
    assert '<div class="mega mega--static" id="ui-mega-steel" data-mega-panel>' in html
    assert '<div class="mega mega--static" id="ui-mega-interior" data-mega-panel>' in html
    assert 'aria-expanded="true" aria-controls="ui-drawer-acc-steel"' in html
    assert '<div class="drawer-menu__panel" id="ui-drawer-acc-steel">' in html
    assert "/planner" not in "".join(parse(html).hrefs)


# ---------- The row fits at 1100 px (measured with Archivo) ----------

CHEVRON = 24
ICON = 22


def text_width(words, size):
    font = ImageFont.truetype(str(FONT), size)
    font.set_variation_by_axes([540, 100])  # The links' weight, normal width.
    return sum(font.getlength(word) for word in words)


def clamp(low, value, high):
    return max(low, min(value, high))


def full_row_room(width):
    """Space left in the full header's menu row (seven full names, chevrons, the 3D link)."""
    gutter = clamp(16, 0.044 * width, 64)
    row = min(width, 1440) - 2 * gutter
    gap = clamp(14, 0.015 * width, 40)
    used = text_width([*TOP_LABELS, "Plan your space in 3D"], 16) + 6 * CHEVRON + 7 * gap
    return row - used


def one_row_room(width):
    """Space left in the one-row header, with "My account" showing from 1240 px and room
    kept for a cart count (24 px badge and 8 px gap)."""
    gutter = clamp(16, 0.044 * width, 64)
    size = 16 if width >= 1240 else 15
    account = 8 + text_width(["My account"], 16) if width >= 1240 else 0
    fixed = 120 + 4 * 16 + 3 * ICON + account + 32 + 2 * (clamp(16, 0.03 * width, 44) - 16)
    gap = clamp(8, 0.01 * width, 30)
    used = text_width([*SHORT_VISIBLE, "Plan in 3D"], size) + 6 * CHEVRON + 7 * gap
    return min(width, 1440) - 2 * gutter - fixed - used


@pytest.mark.parametrize("width", [1100, 1150, 1239, 1240, 1300, 1440, 1920])
def test_menu_rows_fit_from_1100_px(width):
    assert full_row_room(width) >= 8, full_row_room(width)
    assert one_row_room(width) >= 8, one_row_room(width)


def test_measured_values_match_the_css():
    rules = css()
    assert "gap: 0 clamp(0.875rem, 1.5vw, 2.5rem);" in rules  # 14-40 px, full header
    assert "gap: 0 clamp(8px, 1vw, 30px)" in rules  # one-row header
    assert "column-gap: 16px;" in rules
    assert ".site-header.is-small .site-header__logo { width: 7.5rem; }" in rules


# ---------- Drawer tiles: short labels on one line ----------


@pytest.mark.django_db
def test_every_tile_label_has_the_no_wrap_class(client, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        fill_settings(address_line1="1 Main Road", city="Kochi", pincode="682001")
    drawer = drawer_of(client.get("/").content.decode())
    tiles = drawer[drawer.index('<ul class="drawer-tiles">') : drawer.index("</ul>")]
    assert tiles.count("<li>") == 4
    assert tiles.count('<span class="drawer-tiles__label">') == 4
    # Each accessible name contains its visible word; no title attribute.
    for visible, spoken in zip(visible_tile_labels(tiles), spoken_tile_names(tiles), strict=True):
        assert visible.split()[0].lower() in spoken.lower(), (visible, spoken)
    assert "title=" not in tiles


def test_tile_style():
    rules = css()
    assert "grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px;" in rules
    tile = re.search(r"\.drawer-tiles a \{([^}]*)\}", rules).group(1)
    for part in (
        "gap: 6px;",
        "min-height: 72px;",
        "padding: 12px 4px;",
        "background: var(--color-panel);",
    ):
        assert part in tile, part
    assert ".drawer-tiles svg { flex: none; width: 22px; height: 22px; }" in rules
    assert (
        ".drawer-tiles__label { font-size: 14px; font-weight: 560; line-height: 1.2; "
        "white-space: nowrap; }"
    ) in rules
    assert "width: min(24rem, 88vw);" in rules
    assert (
        "@media (max-width: 27.05em) { /* below 433 px */ "
        ".drawer-tiles { grid-template-columns: repeat(2, minmax(0, 1fr)); }"
    ) in rules


def tile_label_room(screen):
    """Space for a label inside one of four tiles: drawer min(384, 88% of the screen), 16 px
    list padding each side, three 8 px gaps, 4 px tile padding each side."""
    drawer = min(384, 0.88 * screen)
    return (drawer - 2 * 16 - 3 * 8) / 4 - 2 * 4


def test_four_tiles_fit_from_433_px_and_not_below():
    font = ImageFont.truetype(str(FONT), 1000)
    font.set_variation_by_axes([560, 100])
    labels = ("Offers", "3D plan", "Showroom", "Account")
    widest = max(font.getlength(label) for label in labels) * 14 / 1000
    assert round(widest) == 70  # "Showroom"
    for screen in (433, 500, 1099):
        assert tile_label_room(screen) >= widest + 3, screen
    # Below 433 px it would leave less than 3 px to spare, so the tiles go two by two.
    assert tile_label_room(431) < widest + 3
    assert tile_label_room(360) < widest
    # Two by two at 360 px: icon, 8 px gap and label in half the row.
    half = (0.88 * 360 - 2 * 16 - 8) / 2 - 2 * 12
    assert half >= 22 + 8 + widest
