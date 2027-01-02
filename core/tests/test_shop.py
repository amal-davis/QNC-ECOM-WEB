"""The shop listing (S1, PRD page 6, docs/DESIGN.md "Shop listing"): /shop/,
/shop/<category>/ and /shop/<category>/<sub>/, with filters, sort and pages as GET
parameters. Products come from catalog.sample until S2."""

import json
import re
from collections import Counter
from pathlib import Path

import pytest
from django.http import QueryDict

from catalog import database, sample
from catalog.tests.factory import copy_samples
from core import nav_sample

HEADING_PRODUCTS = '<h2 class="visually-hidden">Products</h2>'


# Second pictures of the first 47 that are room or category pictures, with other widths.
NON_PRODUCT_PICTURES = {
    "living.jpg", "bedroom.jpg", "dining.jpg", "kitchen.jpg", "c_sofas.jpg", "c_steel.jpg",
    "c_wooden.jpg", "c_kids.jpg", "c_acc.jpg",
}  # fmt: skip


@pytest.fixture(params=["sample", "database"])
def client(request, client):
    """Every page test here runs twice: on the samples, and on the same products as rows in the
    database, with the sample discounts as their prior prices."""
    if request.param == "database":
        request.getfixturevalue("db")
        request.getfixturevalue("settings").CATALOGUE_SOURCE = "database"
        prior = copy_samples()
        request.getfixturevalue("monkeypatch").setattr(database, "prior_prices", lambda: prior)
    return client


def get(client, path, status=200):
    response = client.get(path)
    assert response.status_code == status, path
    return response.content.decode()


def cards(html):
    """The product names on the page, in order."""
    return re.findall(r'<a class="product-card__link" href="/product/[^"/]+/">([^<]+)</a>', html)


def count_line(html):
    return re.search(r'<p class="shop-bar__count">(\d+) products?</p>', html).group(1)


def listing(category=None, sub=None, query=""):
    return sample.list_products(category, sub, QueryDict(query))


# ---------- Sample data ----------


def test_sample_products():
    products = sample.sample_products()
    assert len(products) >= 90
    assert len({p.slug for p in products}) == len(products)
    assert len({p.name for p in products}) == len(products)
    for p in products:
        assert p.category in sample.CATEGORIES
        assert (p.category, p.sub) in nav_sample.subcategories(), p.name
        assert p.price == int(p.price) and p.price > 0  # Whole rupees.
        assert len(p.pictures) in (1, 2) and len(set(p.pictures)) == len(p.pictures)
        assert p.material and p.colour and p.size
    assert {p.category for p in products} == set(sample.CATEGORIES)
    assert any(p.made_to_order for p in products) and not all(p.made_to_order for p in products)


def test_products_per_category():
    count = Counter(p.category for p in sample.sample_products())
    assert count == {"sofas": 27, "steel": 25, "wooden": 26, "kids": 5, "accessories": 8}
    for category in ("sofas", "steel", "wooden"):
        assert count[category] >= 24, category
    assert sum(count.values()) >= 90


def test_first_47_products_unchanged():
    """The first 47 keep their names, prices and two pictures each."""
    first = sample.sample_products()[:47]
    assert len(sample.SAMPLE_PRODUCTS_DATA) == 47
    assert [p.name for p in first] == [row[0] for row in sample.SAMPLE_PRODUCTS_DATA]
    assert [int(p.price) for p in first] == [row[7] for row in sample.SAMPLE_PRODUCTS_DATA]
    assert all(len(p.pictures) == 2 and "/" not in p.pictures[0] for p in first)


def test_set_2_products_map_to_real_sub_categories():
    """products.json's product types match our sub-categories; none is made up."""
    assert len(sample.SET2_PRODUCTS_DATA) == 30 + 14
    real = nav_sample.subcategories()
    for (category, kind), sub in sample.SET2_TYPES.items():
        assert (category, sub) in real, (category, kind)
    for _pic, name, category, kind, *_ in sample.SET2_PRODUCTS_DATA:
        assert (category, kind) in sample.SET2_TYPES, name
    by_name = {p.name: p for p in sample.sample_products()}
    expected = {
        "Five shelf bookcase, teak and brass": ("wooden", "bookshelves"),
        "Kids cot with drawers, white": ("kids", "cots-and-beds"),
        "Floor lamp, black": ("accessories", "floor-lamps"),
        "Round side table, teak": ("wooden", "coffee-tables"),
        "Two door steel almirah, white": ("steel", "two-door-almirahs"),
        "Curved velvet sofa, navy": ("sofas", "3-seater"),
        "Lounge chair, navy": ("sofas", "single-seater"),
        "Single steel cot with rail headboard, black": ("steel", "cots"),
        "Steel bunk bed, slate": ("steel", "bunk-beds"),
    }
    for name, place in expected.items():
        assert (by_name[name].category, by_name[name].sub) == place, name


def test_set_2_pictures_one_each_no_hover():
    for p in sample.sample_products()[47:]:
        assert len(p.pictures) == 1 and p.pictures[0].startswith("products/p_"), p.name
        card = sample._card(p)
        assert card["image2"] is None
        assert card["image"]["width"] == 720 == card["image"]["height"]


def test_reused_pictures_keep_their_colour():
    """A picture used twice names the same colour both times."""
    colours = {}
    for row in sample.SET2_PRODUCTS_DATA:
        colours.setdefault(row[0], set()).add(row[5])
    assert all(len(found) == 1 for found in colours.values()), colours


def test_set_2_mrps(samples_on):
    by_name = {p.name: p for p in sample.sample_products()}
    assert by_name["Three seater fabric sofa, navy"].mrp == 39999
    assert by_name["Three seater fabric sofa, cream"].mrp is None
    assert by_name["One door steel almirah, light grey"].discount == 9


def test_sample_pictures_exist(settings):
    folder = Path(settings.BASE_DIR) / "static" / "images" / "sample"
    for p in sample.sample_products():
        for name in p.pictures:
            assert (folder / name).is_file(), name


def test_every_product_picture_has_all_three_sizes(settings):
    """The card srcset lists 400, 600 and the full size: every file is on disk."""
    folder = Path(settings.BASE_DIR) / "static" / "images" / "sample"
    for p in sample.sample_products():
        for name in p.pictures:
            image = sample.picture(name)
            files = [entry.split()[0] for entry in image["srcset"].split(", ")]
            widths = [int(entry.split()[1][:-1]) for entry in image["srcset"].split(", ")]
            assert widths[:2] == [400, 600] or name in NON_PRODUCT_PICTURES, (name, widths)
            for url in files:
                assert (folder / url.split("/images/sample/", 1)[1]).is_file(), url


def test_set_2_picture_sizes(settings):
    from PIL import Image

    folder = Path(settings.BASE_DIR) / "static" / "images" / "sample" / "products"
    pictures = sorted(folder.glob("p_*.jpg"))
    full = [f for f in pictures if not f.stem.endswith(("-400", "-600"))]
    assert len(full) == 30 and len(pictures) == 90
    for f in full:
        for suffix, width in (("", 720), ("-400", 400), ("-600", 600)):
            with Image.open(f.with_name(f"{f.stem}{suffix}.jpg")) as image:
                assert image.size == (width, width), (f.name, suffix)
                assert image.format == "JPEG"
    assert (folder / "CREDITS.txt").is_file()
    assert "720 x 720" in (folder / "CREDITS.txt").read_text(encoding="utf-8")


# ---------- URLs ----------


@pytest.mark.django_db
@pytest.mark.parametrize("slug", list(sample.CATEGORIES))
def test_every_category_page(client, slug):
    html = get(client, f"/shop/{slug}/")
    name, intro, description = sample.CATEGORIES[slug]
    assert f"<h1>{name}</h1>" in html
    assert intro in html
    assert f'<meta name="description" content="{description}">' in html
    assert f"<title>{name} | " in html


@pytest.mark.django_db
def test_every_sub_category_page(client, settings):
    for (category, sub), name in nav_sample.subcategories().items():
        html = get(client, f"/shop/{category}/{sub}/")
        assert f"<h1>{name}</h1>" in html, sub
        expected = sum(
            1 for p in sample.sample_products() if p.category == category and p.sub == sub
        )
        if settings.CATALOGUE_SOURCE == "database" and not expected:
            assert "No products here yet" in html, sub
            continue
        assert count_line(html) == str(expected), sub


@pytest.mark.django_db
def test_shop_all(client):
    html = get(client, "/shop/")
    assert "<h1>Shop all</h1>" in html
    assert count_line(html) == str(len(sample.sample_products()))
    # The product type options are the categories.
    for slug, _label in sample.top_links():
        assert f'name="type" value="{slug}"' in html


@pytest.mark.django_db
@pytest.mark.parametrize(
    "path",
    ["/shop/chairs/", "/shop/sofas/no-such-thing/", "/shop/kids/lockers/", "/shop/x/y/"],
)
def test_unknown_category_or_sub_is_404(client, path):
    assert client.get(path).status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize(
    "old, new",
    [
        ("/steel-furniture/", "/shop/steel/"),
        ("/wooden-furniture/", "/shop/wooden/"),
        ("/sofas/", "/shop/sofas/"),
    ],
)
def test_old_category_urls_redirect_for_good(client, old, new):
    response = client.get(old)
    assert response.status_code == 301
    assert response["Location"] == new
    # Any parameters go along.
    assert client.get(old + "?page=2")["Location"] == new + "?page=2"


@pytest.mark.django_db
def test_kids_naming(client):
    html = get(client, "/shop/kids/")
    assert "<h1>Kids furniture</h1>" in html
    assert "<title>Kids furniture | " in html
    assert ">Kids<" in html  # The menu label.


@pytest.mark.django_db
def test_sub_category_slugs_are_short():
    subs = dict(nav_sample.subcategories())
    for slug in ("3-seater", "2-seater", "single-seater", "l-shaped"):
        assert ("sofas", slug) in subs
    for category, sub in subs:
        assert not sub.endswith(f"-{category}") or category == "sofas" and sub == "sofa-cum-beds"


@pytest.mark.django_db
def test_every_header_link_works(client):
    html = get(client, "/shop/")
    header = html[: html.index("</header>")]
    for href in sorted(set(re.findall(r'<a [^>]*href="(/[^"#]*)', header))):
        assert client.get(href).status_code == 200, href


@pytest.mark.django_db
def test_menu_points_at_the_shop(client):
    html = get(client, "/")
    header = html[: html.index("</header>")]
    for slug in ("steel", "wooden", "sofas"):
        assert f'href="/shop/{slug}/"' in header
    assert "/steel-furniture/" not in html and 'href="/sofas/"' not in html


# ---------- Top of the page ----------


@pytest.mark.django_db
def test_breadcrumb(client):
    html = get(client, "/shop/sofas/3-seater/")
    crumb = html[html.index('aria-label="Breadcrumb"') :]
    crumb = crumb[: crumb.index("</nav>")]
    assert 'href="/"' in crumb and 'href="/shop/sofas/">Sofas</a>' in crumb
    assert 'aria-current="page">3 seater sofas' in crumb


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/shop/", "/shop/sofas/", "/shop/sofas/3-seater/"])
def test_no_sub_category_chip_row(client, path):
    html = get(client, path)
    assert "shop-chips" not in html
    assert 'class="chip is-current"' not in html


# ---------- Filter groups ----------


def filter_form(html):
    form = html[html.index('<form class="filters__form"') :]
    return form[: form.index("</form>")]


def group_html(html, key):
    start = html.index(f'data-group="{key}"')
    end = html.find('<div class="filters__group"', start)
    return html[start : end if end != -1 else html.index('<div class="filters__foot">', start)]


def group(result, key):
    return next((g for g in result.groups if g["key"] == key), None)


def options(result, key):
    return {o["value"]: o["count"] for o in group(result, key)["options"]}


@pytest.fixture
def samples_on(settings):
    settings.SHOW_SAMPLE_CONTENT = True


@pytest.fixture
def samples_off(settings):
    settings.SHOW_SAMPLE_CONTENT = False


@pytest.mark.parametrize("category", [None, *sample.CATEGORIES])
def test_only_three_groups(samples_on, category):
    keys = [g["key"] for g in listing(category).groups]
    assert keys == ["price", "type", "discount"]


@pytest.mark.django_db
def test_three_groups_in_the_form(client, samples_on):
    form = filter_form(get(client, "/shop/sofas/"))
    toggles = re.findall(
        r'<h3 id="filter-[a-z]+-title"><button class="filters__toggle" type="button" '
        r'aria-expanded="true" '
        r'aria-controls="filter-([a-z]+)" data-group-toggle>([^<]+)</button></h3>',
        form,
    )
    assert toggles == [("price", "Price"), ("type", "Product type"), ("discount", "Discount")]
    for key, _label in toggles:
        assert f'id="filter-{key}"' in form
    for gone in ("material", "colour", "availability", "swatch", 'name="size"'):
        assert gone not in form


@pytest.mark.django_db
@pytest.mark.parametrize(
    "query",
    [
        "material=fabric",
        "colour=grey&size=3-seater",
        "availability=in_stock",
        "material=fabric&colour=grey&size=3-seater&availability=made_to_order",
    ],
)
def test_old_parameters_are_ignored(client, query):
    html = get(client, "/shop/sofas/?" + query)
    assert count_line(html) == str(listing("sofas").total)
    assert '<div class="shop-chosen">' not in html
    assert '<meta name="robots"' not in html  # Still indexable.
    assert '<link rel="canonical" href="http://testserver/shop/sofas/">' in html
    for key in ("material", "colour", "availability"):
        assert f"{key}=" not in filter_form(html)


# ---------- Product type ----------


def test_type_options_are_sub_categories_or_categories():
    present = {p.sub for p in sample.sample_products() if p.category == "steel"}
    assert list(options(listing("steel"), "type")) == [
        slug for slug, _ in sample.sub_links("steel") if slug in present
    ]
    assert list(options(listing(), "type")) == [slug for slug, _ in sample.top_links()]
    labels = [o["label"] for o in group(listing(), "type")["options"]]
    assert labels == [sample.CATEGORIES[slug][0] for slug, _ in sample.top_links()]


@pytest.mark.django_db
def test_type_option_markup(client):
    html = get(client, "/shop/steel/")
    lockers = listing("steel", "lockers").total
    assert (
        '<input class="check" type="checkbox" name="type" value="lockers"> '
        f'<span class="filters__label">Lockers <span class="filters__count">({lockers}'
    ) in " ".join(group_html(html, "type").split())


@pytest.mark.django_db
def test_clean_url_shows_its_box_ticked(client):
    html = get(client, "/shop/steel/lockers/")
    assert 'name="type" value="lockers" checked' in group_html(html, "type")
    assert group_html(html, "type").count(" checked") == 1
    assert "<h1>Lockers</h1>" in html
    assert '<meta name="robots"' not in html
    assert '<link rel="canonical" href="http://testserver/shop/steel/lockers/">' in html
    # The form sends to the category URL.
    assert '<form class="filters__form" method="get" action="/shop/steel/">' in html


@pytest.mark.django_db
@pytest.mark.parametrize(
    "path, location",
    [
        ("/shop/steel/?type=lockers", "/shop/steel/lockers/"),
        (
            "/shop/steel/?type=lockers&price=5000-&discount=20&sort=newest&page=2",
            "/shop/steel/lockers/?price=5000-&discount=20&sort=newest",
        ),
        ("/shop/?type=sofas", "/shop/sofas/"),
        ("/shop/?type=sofas&price=-50000&page=3", "/shop/sofas/?price=-50000"),
        ("/shop/steel/?type=lockers&type=nonsense", "/shop/steel/lockers/"),
        ("/shop/steel/?type=lockers&material=steel", "/shop/steel/lockers/"),
    ],
)
def test_one_type_goes_to_its_clean_url(client, path, location):
    """302, keeping price, discount and sort, never the page number."""
    response = client.get(path)
    assert response.status_code == 302
    assert response["Location"] == location


@pytest.mark.django_db
def test_two_types_stay_on_the_category_url(client):
    html = get(client, "/shop/steel/?type=lockers&type=cots")
    both = listing("steel", "lockers").total + listing("steel", "cots").total
    assert count_line(html) == str(both)
    assert '<meta name="robots" content="noindex, follow">' in html
    assert '<link rel="canonical" href="http://testserver/shop/steel/">' in html
    form = group_html(html, "type")
    assert 'value="lockers" checked' in form and 'value="cots" checked' in form
    assert "<h1>Steel furniture</h1>" in html


@pytest.mark.django_db
def test_two_categories_from_shop_all(client):
    html = get(client, "/shop/?type=sofas&type=kids")
    total = listing("sofas").total + listing("kids").total
    assert count_line(html) == str(total)
    assert '<meta name="robots" content="noindex, follow">' in html
    assert '<link rel="canonical" href="http://testserver/shop/">' in html


@pytest.mark.django_db
def test_second_type_from_a_clean_url(client):
    """On /shop/steel/lockers/ Lockers is ticked and the form sends to /shop/steel/, so
    ticking Cots gives /shop/steel/?type=lockers&type=cots."""
    html = get(client, "/shop/steel/lockers/?sort=newest")
    form = filter_form(html)
    assert 'action="/shop/steel/"' in form and 'value="lockers" checked' in form
    assert '<input type="hidden" name="sort" value="newest">' in form
    # What the browser sends after ticking Cots: it stays, with both ticked.
    response = client.get("/shop/steel/?sort=newest&type=lockers&type=cots")
    assert response.status_code == 200
    ticked = group_html(response.content.decode(), "type")
    assert 'value="lockers" checked' in ticked and 'value="cots" checked' in ticked


@pytest.mark.django_db
def test_no_type_is_the_category_page(client):
    # Unticking the last type sends no type at all.
    html = get(client, "/shop/steel/?sort=newest")
    assert "<h1>Steel furniture</h1>" in html
    assert " checked" not in group_html(html, "type")


@pytest.mark.django_db
def test_type_parameter_on_a_clean_url_is_ignored(client):
    html = get(client, "/shop/steel/lockers/?type=cots")
    assert count_line(html) == str(listing("steel", "lockers").total)


def test_type_counts_ignore_their_own_choice():
    """After ticking Lockers the other types still count the products they would add."""
    plain = options(listing("steel"), "type")
    ticked = options(listing("steel", "lockers"), "type")
    assert ticked == plain
    assert all(count > 0 for count in ticked.values())
    assert options(listing("steel", None, "type=lockers&type=cots"), "type") == plain


def test_type_counts_follow_price_and_discount(samples_on):
    result = listing("steel", None, "price=-10000&discount=10")
    products = [p for p in sample.sample_products() if p.category == "steel"]
    for slug, count in options(result, "type").items():
        expected = sum(
            1 for p in products if p.sub == slug and p.price <= 10000 and p.discount >= 10
        )
        assert count == expected, slug


@pytest.mark.django_db
def test_type_clear_and_chips(client):
    html = get(client, "/shop/steel/?type=lockers&type=cots&price=5000-&sort=newest")
    assert (
        '<a class="filters__clear" href="/shop/steel/?price=5000-&amp;sort=newest" '
        "data-group-clear>"
    ) in group_html(html, "type")
    chosen = html[html.index('<div class="shop-chosen">') :]
    chosen = chosen[: chosen.index("</div>")]
    # Removing one of two leaves one: its clean URL.
    assert 'href="/shop/steel/cots/?price=5000-&amp;sort=newest">Lockers' in chosen
    assert 'href="/shop/steel/lockers/?price=5000-&amp;sort=newest">Steel cots' in chosen
    clean = get(client, "/shop/steel/lockers/")
    assert 'href="/shop/steel/">Lockers' in clean
    assert 'class="shop-bar__on">(1' in clean


@pytest.mark.django_db
def test_type_show_all_after_six(client):
    type_group = group(listing("steel"), "type")
    assert len(type_group["options"]) > 6
    assert type_group["more"] == len(type_group["options"])
    html = group_html(get(client, "/shop/steel/"), "type")
    assert html.startswith('data-group="type" data-collapsed>')
    assert html.count('<li class="is-extra">') == len(type_group["options"]) - 6
    assert f">Show all ({len(type_group['options'])})</button>" in html
    seventh = type_group["options"][6]["value"]
    ticked = group_html(get(client, f"/shop/steel/{seventh}/"), "type")
    assert ticked.startswith('data-group="type">') and ">Show fewer</button>" in ticked


# ---------- Discount ----------


@pytest.mark.parametrize(
    "mrp, price, percent",
    [
        (10000, 9000, 10),
        (10000, 9001, 9),  # 9.99% is 9%: rounded down.
        (12500, 10000, 20),
        (999, 600, 39),
        (10000, 10000, 0),  # Equal: no discount.
        (9000, 10000, 0),  # Lower: no discount.
        (None, 10000, 0),
    ],
)
def test_discount_maths(mrp, price, percent):
    from decimal import Decimal

    product = sample.sample_products()[0]
    product.price = Decimal(price)
    product.mrp = None if mrp is None else Decimal(mrp)
    assert product.discount == percent


def test_sample_mrps(samples_on):
    products = sample.sample_products()
    with_mrp = [p for p in products if p.mrp]
    assert abs(len(with_mrp) - len(products) / 2) <= 2  # About half.
    for p in with_mrp:
        assert p.mrp > p.price and p.mrp == int(p.mrp)
        assert 5 <= p.discount <= 40, p.name


def test_no_sample_products_without_sample_content(samples_off):
    assert sample.sample_products() == []


def test_no_discount_without_the_prior_price_rule(monkeypatch, samples_on):
    """The switch itself: with products that have an MRP, as S2 will have on production."""
    monkeypatch.setattr("core.templatetags.money.prior_price_shown", lambda: False)
    monkeypatch.setattr(sample, "_sample_mrp", lambda index, price: price * 2)
    assert any(p.mrp for p in sample.sample_products())
    assert not any(p.discount for p in sample.sample_products())
    for category in (None, *sample.CATEGORIES):
        assert [g["key"] for g in listing(category).groups] == ["price", "type"]


@pytest.mark.django_db
def test_no_struck_price_anywhere_without_the_prior_price_rule(client, monkeypatch, samples_on):
    monkeypatch.setattr("core.templatetags.money.prior_price_shown", lambda: False)
    with_mrp = next(p.slug for p in sample.sample_products() if p.mrp)
    for path in ("/", "/shop/", "/shop/search/?q=sofa", f"/product/{with_mrp}/", "/cart/"):
        html = get(client, path)
        assert "₹" in html, path
        for gone in (
            "price__mrp",
            "price__off",
            "% off",
            'data-group="discount"',
            "data-cart-saving",
        ):
            assert gone not in html.replace("15% off steel almirahs", ""), (path, gone)


@pytest.mark.django_db
@pytest.mark.parametrize("client", ["sample"], indirect=True)
def test_the_sample_menu_keeps_its_empty_sub_categories(client):
    html = get(client, "/shop/steel/office-chairs/")
    assert "No products match these filters" in html and "No products here yet" not in html
    assert "noindex" not in html and html.count('href="/shop/steel/office-chairs/"') >= 2


@pytest.mark.django_db
@pytest.mark.parametrize("client", ["sample"], indirect=True)  # the real products stay
def test_empty_shop_without_sample_content(client, samples_off):
    html = get(client, "/shop/steel/?price=1000-2000&sort=price_asc")
    assert "Products are coming soon" in html and "shop-filters" not in html
    assert '<meta name="robots" content="noindex, follow">' in html
    assert client.get("/product/two-door-steel-almirah-with-locker/").status_code == 404


def test_discount_options(samples_on):
    discount = group(listing(), "discount")
    assert discount["kind"] == "radio"
    products = sample.sample_products()
    for option in discount["options"]:
        expected = sum(1 for p in products if p.discount >= int(option["value"]))
        assert option["count"] == expected > 0
    shown = [d[1] for d in sample.DISCOUNTS if any(p.discount >= int(d[0]) for p in products)]
    assert [o["label"] for o in discount["options"]] == shown


def test_discount_options_need_a_product(samples_on):
    # Kids: 15% and 22% only, so no 30% or 40% option.
    assert list(options(listing("kids"), "discount")) == ["10", "20"]


def test_discount_group_hides_with_no_discount(samples_on):
    # Lockers have no sample MRP.
    assert group(listing("steel", "lockers"), "discount") is None


@pytest.mark.parametrize(
    "value, applied",
    [("10", True), ("20", True), ("30", True), ("40", True), ("15", False), ("x", False),
     ("", False), ("-10", False)],
)  # fmt: skip
def test_discount_url(samples_on, value, applied):
    result = listing(None, None, f"discount={value}")
    products = sample.sample_products()
    if applied:
        assert result.total == sum(1 for p in products if p.discount >= int(value))
        assert [c["label"] for c in result.chosen] == [f"{value}% off and above"]
    else:
        assert result.total == len(products) and not result.chosen


def test_discount_counts_ignore_their_own_choice(samples_on):
    plain = options(listing("sofas"), "discount")
    assert options(listing("sofas", None, "discount=30"), "discount") == plain
    # They follow price and type.
    result = listing("sofas", None, "type=3-seater&type=l-shaped&price=-40000&discount=10")
    products = [p for p in sample.sample_products() if p.category == "sofas"]
    for value, count in options(result, "discount").items():
        expected = sum(
            1
            for p in products
            if p.sub in ("3-seater", "l-shaped") and p.price <= 40000 and p.discount >= int(value)
        )
        assert count == expected, value


@pytest.mark.django_db
def test_discount_markup(client, samples_on):
    html = group_html(get(client, "/shop/sofas/?discount=20&sort=newest"), "discount")
    assert '<input class="radio" type="radio" name="discount" value="20" checked>' in html
    assert '<a class="filters__clear" href="/shop/sofas/?sort=newest" data-group-clear>' in html
    assert '<legend class="visually-hidden">Discount</legend>' in html


@pytest.mark.django_db
def test_discount_chip(client, samples_on):
    html = get(client, "/shop/sofas/?discount=20")
    assert '<a class="chip chip--remove" href="/shop/sofas/">20% off and above<svg' in html


def test_live_count_data(samples_on):
    """The phone panel's data has what "Show N products" needs from every group."""
    result = listing("sofas")
    assert set(result.data[0]) == {"price", "type", "discount"}
    assert len(result.data) == result.total
    assert {t for r in result.data for t in r["type"]} <= {
        slug for slug, _ in sample.sub_links("sofas")
    }


# ---------- Clear and Clear all ----------


@pytest.mark.django_db
def test_clear_per_group_only_with_a_choice(client, samples_on):
    html = get(client, "/shop/sofas/?price=20000-&discount=10")
    assert 'href="/shop/sofas/?discount=10" data-group-clear' in group_html(html, "price")
    assert 'href="/shop/sofas/?price=20000-" data-group-clear' in group_html(html, "discount")
    assert "data-group-clear" not in group_html(html, "type")


@pytest.mark.django_db
def test_clear_all_keeps_the_sort(client):
    html = get(client, "/shop/steel/lockers/?price=5000-&sort=newest")
    assert '<a class="shop-chosen__clear" href="/shop/steel/?sort=newest">Clear all</a>' in html
    assert 'href="/shop/steel/?sort=newest" data-filters-clear>Clear all</a>' in html


# ---------- Price ----------


@pytest.mark.parametrize(
    "value, limits",
    [
        ("20000-50000", (20000, 50000)),
        ("20000-", (20000, None)),
        ("-50000", (None, 50000)),
        ("020000-", (20000, None)),
        ("12000-12000", (12000, 12000)),
        ("-", None),
        ("", None),
        ("50000-20000", None),
        ("abc-", None),
        ("20000", None),
        ("1.5-2", None),
        ("-20000-", None),
    ],
)
def test_price_url_formats(value, limits):
    assert sample.parse_price(value) == limits


def test_price_values_are_written_one_way():
    assert sample.chosen_values(QueryDict("price=020000-"))["price"] == ["20000-"]
    assert sample.chosen_values(QueryDict("price=x&price=-50000"))["price"] == ["-50000"]
    assert sample.chosen_values(QueryDict("price=50000-1"))["price"] == []


@pytest.mark.parametrize(
    "query, check",
    [
        ("price=0-10000", lambda p: p.price <= 10000),
        ("price=10000-20000", lambda p: 10000 <= p.price <= 20000),
        ("price=50000-", lambda p: p.price >= 50000),
        ("price=-9999", lambda p: p.price <= 9999),
        ("price=12000-", lambda p: p.price >= 12000),
    ],
)
def test_price_filter(query, check):
    expected = [p for p in sample.sample_products() if check(p)]
    assert expected
    assert listing(None, None, query).total == len(expected)


def test_price_ends_are_included():
    sofas = [p for p in sample.sample_products() if p.category == "sofas"]
    cheapest = min(int(p.price) for p in sofas)
    assert listing("sofas", None, f"price={cheapest}-{cheapest}").total >= 1
    assert listing("sofas", None, f"price=-{cheapest - 1}").total == 0


def test_invalid_price_is_ignored():
    for value in ("50000-20000", "abc", "-", "1e5-"):
        result = listing("sofas", None, f"price={value}")
        assert result.total == listing("sofas").total, value
        assert not result.chosen and not result.groups[0]["chosen"]


@pytest.mark.parametrize(
    "category, first, last",
    [
        (None, 0, 150000),
        ("sofas", 5000, 100000),
        ("steel", 5000, 25000),
        ("wooden", 2000, 150000),  # The ₹3,999 side table.
        ("kids", 5000, 40000),
        ("accessories", 0, 5000),
    ],
)
def test_price_steps_per_category(category, first, last):
    steps = listing(category).groups[0]["steps"]
    assert steps[0] == first and steps[-1] == last
    ladder = sample.PRICE_LADDER
    assert steps == ladder[ladder.index(first) : ladder.index(last) + 1]


def test_price_ladder():
    assert sample.PRICE_LADDER == [
        0, 1000, 2000, 5000, 10000, 15000, 20000, 25000, 30000, 40000, 50000, 75000,
        100000, 150000, 200000, 300000, 500000,
    ]  # fmt: skip


def test_price_steps_edge_cases():
    assert sample.price_steps([]) == [0, 1000]
    one = sample.sample_products()[0]
    steps = sample.price_steps([one])
    assert len(steps) >= 2 and steps[0] <= one.price <= steps[-1]


def slider_input(price, which):
    return re.search(
        rf'<input class="price-slider__input price-slider__input--{which}"[^>]*>', price
    ).group()


@pytest.mark.django_db
def test_price_slider_markup(client):
    """The reference markup (design/QNC-price-slider/price-slider.html): labelled range
    inputs holding step numbers set from the URL, and data-steps from the server."""
    price = group_html(get(client, "/shop/sofas/?price=20000-50000"), "price")
    steps = listing("sofas").groups[0]["steps"]
    last = len(steps) - 1
    assert '<h3 id="filter-price-title">' in price
    assert (
        '<div class="price-slider" role="group" aria-labelledby="filter-price-title" '
        f'data-steps="{",".join(str(s) for s in steps)}" style="--ps-lo-n: '
    ) in price
    assert "data-exact-" not in price  # Both amounts are on steps.
    assert '<div class="price-slider__track">' in price
    assert '<span class="price-slider__fill" aria-hidden="true"></span>' in price
    low, high = steps.index(20000), steps.index(50000)
    assert slider_input(price, "lo") == (
        '<input class="price-slider__input price-slider__input--lo" type="range" '
        f'aria-label="Lowest price" min="0" max="{last}" step="1" value="{low}" '
        'aria-valuetext="₹20,000">'
    )
    assert slider_input(price, "hi") == (
        '<input class="price-slider__input price-slider__input--hi" type="range" '
        f'aria-label="Highest price" min="0" max="{last}" step="1" value="{high}" '
        'aria-valuetext="₹50,000">'
    )
    assert f"--ps-lo-n: {low / last:.4f}; --ps-hi-n: {high / last:.4f}" in price
    assert (
        '<div class="price-slider__values" aria-hidden="true">\n                  '
        '<output data-out="lo">₹20,000</output><output data-out="hi">₹50,000</output>'
    ) in price
    # The range inputs send nothing; shop.js fills the hidden field.
    assert 'name="price_' not in re.sub(r"<noscript>.*?</noscript>", "", price, flags=re.S)
    assert (
        '<input type="hidden" name="price" value="20000-50000" disabled data-price-value>' in price
    )


@pytest.mark.django_db
def test_price_slider_open_ends(client):
    price = group_html(get(client, "/shop/sofas/"), "price")
    steps = listing("sofas").groups[0]["steps"]
    assert 'value="0" aria-valuetext="₹5,000">' in slider_input(price, "lo")
    assert f'value="{len(steps) - 1}" aria-valuetext="₹1,00,000">' in slider_input(price, "hi")
    assert "data-exact-" not in price
    assert '<input type="hidden" name="price" value="" disabled data-price-value>' in price


@pytest.mark.django_db
def test_slider_box_is_never_a_flex_price_line(client):
    """The cause of the zero width: the group's box had the card's "price" class
    (components.css: display flex), so the slider shrank to its content."""
    for path in ("/shop/sofas/", "/shop/", "/shop/steel/lockers/?price=5000-"):
        price = group_html(get(client, path), "price")
        classes = " ".join(re.findall(r'class="([^"]+)"', price)).split()
        assert "price" not in classes, path
        assert '<div class="filters__options filters__price" id="filter-price" data-price>' in price
    css = css_text()
    assert ".filters__price { display: block; width: 100%; min-width: 0; }" in css
    box = rule(css, ".price-slider")
    assert "display: block;" in box and "width: 100%;" in box and "min-width: 0;" in box
    assert "width: 100%;" in rule(css, ".price-slider__track")
    assert ".no-js .price-slider { display: none; }" in css


@pytest.mark.django_db
def test_price_drop_downs_only_in_noscript(client):
    price = group_html(get(client, "/shop/sofas/?price=20000-"), "price")
    outside = re.sub(r"<noscript>.*?</noscript>", "", price, flags=re.S)
    assert "<select" not in outside
    fallback = re.search(r"<noscript>(.*?)</noscript>", price, re.S).group(1)
    assert '<select id="price-min" name="price_min">' in fallback
    assert '<select id="price-max" name="price_max">' in fallback
    assert '<option value="20000" selected>₹20,000</option>' in fallback
    assert '<option value="" selected>Max</option>' in fallback
    # Without JavaScript the Apply button sends the form.
    form = filter_form(get(client, "/shop/sofas/"))
    assert '<button class="btn btn--dark" type="submit" data-filters-apply>Apply filters' in form


@pytest.mark.django_db
def test_price_off_a_step(client):
    """price=12000-: the filter uses 12,000 exactly; the handle sits at the nearest step
    (10,000) and data-exact-lo keeps 12,000 for the label and the URL."""
    html = get(client, "/shop/sofas/?price=12000-")
    sofas = [p for p in sample.sample_products() if p.category == "sofas"]
    assert count_line(html) == str(sum(1 for p in sofas if p.price >= 12000))
    assert sum(1 for p in sofas if 10000 <= p.price < 12000) >= 1  # 10,000 would differ.
    price = group_html(html, "price")
    steps = listing("sofas").groups[0]["steps"]
    assert f'value="{steps.index(10000)}" aria-valuetext="₹12,000">' in slider_input(price, "lo")
    assert 'data-exact-lo="12000"' in price and "data-exact-hi" not in price
    assert '<output data-out="lo">₹12,000</output>' in price
    assert '<input type="hidden" name="price" value="12000-" disabled data-price-value>' in price
    assert '<option value="12000" selected>₹12,000</option>' in price  # The fallback.


@pytest.mark.parametrize(
    "query, exact_low, exact_high",
    [
        ("price=20000-50000", None, None),
        ("price=12000-", 12000, None),
        ("price=-12500", None, 12500),
        ("price=12000-48000", 12000, 48000),
        ("price=1000-", 1000, None),  # Under the first step: at step 0, kept exact.
        ("price=-200000", None, 200000),  # Over the last step.
        ("price=100000-", 100000, None),  # On the last step: moved down one, kept exact.
    ],
)
def test_exact_amounts_only_off_a_step(query, exact_low, exact_high):
    g = listing("sofas", None, query).groups[0]
    assert (g["exact_low"], g["exact_high"]) == (exact_low, exact_high)


def test_price_handles_never_meet():
    for query in ("price=100000-", "price=-5000", "price=12000-12500", "price=99000-"):
        g = listing("sofas", None, query).groups[0]
        assert 0 <= g["low_index"] < g["high_index"] <= g["last_index"], query


@pytest.mark.django_db
@pytest.mark.parametrize(
    "query, location",
    [
        ("price_min=20000&price_max=", "/shop/sofas/?price=20000-"),
        ("price_min=&price_max=50000", "/shop/sofas/?price=-50000"),
        ("price_min=20000&price_max=50000", "/shop/sofas/?price=20000-50000"),
        ("price_min=&price_max=", "/shop/sofas/"),
        (
            "material=fabric&price=1-2&price_min=10000&price_max=&sort=newest&page=2",
            "/shop/sofas/?price=10000-&sort=newest",
        ),
        ("type=3-seater&price_min=10000&price_max=", "/shop/sofas/3-seater/?price=10000-"),
        (
            "type=3-seater&type=l-shaped&price_min=&price_max=50000",
            "/shop/sofas/?type=3-seater&type=l-shaped&price=-50000",
        ),
    ],
)
def test_price_drop_downs_redirect_without_javascript(client, query, location):
    response = client.get("/shop/sofas/?" + query)
    assert response.status_code == 302
    assert response["Location"] == location


@pytest.mark.django_db
def test_price_chip_labels(client):
    for query, label in [
        ("price=20000-50000", "₹20,000 to ₹50,000"),
        ("price=20000-", "From ₹20,000"),
        ("price=-50000", "Up to ₹50,000"),
    ]:
        html = get(client, "/shop/sofas/?" + query)
        assert f'<a class="chip chip--remove" href="/shop/sofas/">{label}<svg' in html, query


# ---------- Count, sort list ----------


@pytest.mark.django_db
def test_count_shows_once(client):
    for path in ("/shop/", "/shop/sofas/?price=-20000", "/shop/kids/?price=-1"):
        html = get(client, path)
        bar = re.sub(r'<p class="shop-showing">.*?</p>', "", html)
        assert len(re.findall(r"\d+ products?</p>", bar)) == 1, path
        assert html.count('class="shop-bar__count"') == 1


@pytest.mark.django_db
def test_sort_list_markup(client):
    html = get(client, "/shop/sofas/?type=3-seater&type=l-shaped&sort=price_asc&page=2")
    assert (
        '<button class="shop-bar__button sort__toggle" type="button" aria-expanded="false" '
        'aria-controls="shop-sort-list" data-sort-toggle>Sort<span class="sort__current">: '
        "Price low to high</span>"
    ) in html
    marker = '<div class="sort__panel" id="shop-sort-list" hidden data-sort-panel>'
    panel = html[html.index(marker) :]
    panel = panel[: panel.index("</ul>")]
    links = re.findall(
        r'<a class="sort__option" href="([^"]+)"( aria-current="true")?>([^<]+)</a>', panel
    )
    base = "/shop/sofas/?type=3-seater&amp;type=l-shaped"
    assert links == [
        (base, "", "Featured"),
        (base + "&amp;sort=price_asc", ' aria-current="true"', "Price low to high"),
        (base + "&amp;sort=price_desc", "", "Price high to low"),
        (base + "&amp;sort=newest", "", "Newest"),
    ]
    assert '<span class="visually-hidden">Close sort</span>' in panel
    # On a clean URL the sort links stay on it.
    clean = get(client, "/shop/sofas/3-seater/")
    assert '<a class="sort__option" href="/shop/sofas/3-seater/?sort=newest">' in clean


def css_text():
    from pathlib import Path

    from django.conf import settings

    return (Path(settings.BASE_DIR) / "static" / "css" / "shop.css").read_text(encoding="utf-8")


def rule(css, selector):
    start = css.index("\n" + selector + " {") + 1  # A rule of its own, not a descendant.
    return css[start : css.index("}", start)]


def test_slider_css():
    """design/QNC-price-slider/price-slider.css, with our tokens."""
    css = css_text()
    box = rule(css, ".price-slider")
    assert "--ps-touch: var(--tap-size);" in box and "--ps-half: 22px;" in box
    assert "--ps-ink: var(--color-ink);" in box and "--ps-navy: var(--color-navy);" in box
    assert "touch-action: none;" in rule(css, ".price-slider__track")
    assert "height: var(--ps-touch);" in rule(css, ".price-slider__track")
    # The line is inset by half the touch area at both ends.
    line = css[css.index(".price-slider__track::before,") :]
    line = line[: line.index("}")]
    assert "left: var(--ps-half);" in line and "right: var(--ps-half);" in line
    assert "height: 2px;" in line
    fill = css[css.index("/* navy part between the handles */") :]
    fill = fill[: fill.index("}")]
    assert "background: var(--ps-navy);" in fill
    assert "var(--ps-lo-n, 0)" in fill and "(1 - var(--ps-hi-n, 1))" in fill
    # Only the handles take the pointer; the 18 px circle is drawn in the 44 px thumb.
    assert "pointer-events: none;" in rule(css, ".price-slider__input")
    thumb = rule(css, ".price-slider__input::-webkit-slider-thumb")
    assert "width: var(--ps-touch);" in thumb and "pointer-events: auto;" in thumb
    assert "var(--ps-white) 0 7px, var(--ps-ink) 7px 9px, transparent 9.5px" in thumb
    assert "pointer-events: auto;" in rule(css, ".price-slider__input::-moz-range-thumb")
    assert ".price-slider.is-lo-on-top .price-slider__input--lo { z-index: 4; }" in css
    assert "justify-content: space-between;" in rule(css, ".price-slider__values")
    # The old hand-made slider is gone.
    for gone in (".price__slider", ".price__rail", ".price__handle", ".price__range"):
        assert gone not in css, gone


def static_js(name):
    from django.conf import settings

    return (Path(settings.BASE_DIR) / "static" / "js" / name).read_text(encoding="utf-8")


def test_price_slider_js_is_the_reference():
    js = static_js("price-slider.js")
    assert 'root.querySelector(".price-slider__input--lo")' in js
    assert "var exactLo = root.dataset.exactLo ? Number(root.dataset.exactLo) : null;" in js
    assert "if (+lo.value > +hi.value) lo.value = hi.value;  // never cross" in js
    assert 'var min = +lo.value === 0 && exactLo === null ? null : value("lo");' in js
    assert 'emit("qnc:price-input");' in js
    assert 'lo.addEventListener("change", function () { emit("qnc:price-change"); });' in js
    assert "root.qncPrice = { result: result, reset: function () {" in js
    assert "window.QNCPriceSlider = { init: initAll };" in js


def test_css_widths_and_panel():
    css = css_text()
    assert ".shop-bar { display: flex; flex-wrap: wrap;" in css
    # The panel footer stays in view: the body scrolls between the head and the footer.
    assert ".js .filters__body { flex: 1; min-height: 0;" in css
    assert ".js .filters__foot { flex: none;" in css
    assert ".sort__option { min-height: 3rem;" in css  # 48 px rows in the phone sort panel.
    line = ".filters__group { padding: 1.25rem 0; border-bottom: 1px solid var(--color-line); }"
    assert line in css
    # No fixed widths wider than a 320 px phone (288 px inside the gutters).
    for number, unit in re.findall(r"(?<![-\w])(?:min-)?width:\s*([\d.]+)(rem|px)", css):
        size = float(number) * (16 if unit == "rem" else 1)
        assert size <= 288, (number, unit)


def test_thin_scrollbar_on_the_column():
    css = css_text()
    desktop = css[css.index("@media (min-width: 68.75em) {\n  .shop {") :]
    column = rule(desktop, "  .filters")
    assert "overflow-y: auto;" in column and "scrollbar-width: thin;" in column
    assert ".filters::-webkit-scrollbar { width: 6px; }" in desktop


def test_shop_js_rules():
    js = static_js("shop.js")
    assert 'var STORE = "qnc-shop-closed-groups";' in js and "window.sessionStorage" in js
    # The price: the slider's value goes in the hidden field; empty means no price.
    assert "value.value = result.param;" in js and "value.disabled = !result.param;" in js
    # Let go: applies from 1100 px (changed()); in the panel only the count.
    change = js[js.index('slider.addEventListener("qnc:price-change"') :]
    assert "changed();" in change[: change.index("});")]
    moving = js[js.index('slider.addEventListener("qnc:price-input"') :]
    assert "if (isPanel()) showCount();" in moving[: moving.index("});")]
    assert (
        "function changed() {\n    if (isPanel()) showCount();\n"
        "    else if (wide.matches) form.submit();" in js
    )
    # The range inputs' own change does not apply anything.
    assert 'if (event.target.type !== "range") changed();' in js
    # Clear in the panel resets the slider.
    assert "slider.qncPrice.reset();" in js
    assert 'if (group.getAttribute("data-group") === "price" && price) price.reset();' in js
    # No pointer-drag code of its own any more.
    for gone in ("setPointerCapture", "pointerdown", "indexAt"):
        assert gone not in js, gone
    # The live count follows every group.
    assert "product.type.some(" in js  # a product can be in more than one place
    assert "product.discount < Number(discount.value)" in js


@pytest.mark.django_db
def test_no_chosen_chips_without_filters(client):
    assert '<div class="shop-chosen">' not in get(client, "/shop/sofas/")


# ---------- Sort ----------


@pytest.mark.parametrize("sort", ["featured", "price_asc", "price_desc", "newest"])
def test_each_sort(sort):
    result = sample.list_products(None, None, QueryDict(f"sort={sort}"))
    all_cards = [
        card
        for n in range(1, result.page.paginator.num_pages + 1)
        for card in sample.list_products(None, None, QueryDict(f"sort={sort}&page={n}")).page
    ]
    prices = [c["price"] for c in all_cards]
    names = [c["name"] for c in all_cards]
    in_order = [p.name for p in sample.sample_products()]
    if sort == "featured":
        assert names == in_order
    elif sort == "price_asc":
        assert prices == sorted(prices)
    elif sort == "price_desc":
        assert prices == sorted(prices, reverse=True)
    else:
        assert names == in_order[::-1]
    assert result.sort == sort


@pytest.mark.django_db
def test_sort_form_keeps_the_filters(client):
    html = get(client, "/shop/sofas/?type=3-seater&type=l-shaped&price=-50000&sort=price_desc")
    form = html[html.index('<form class="sort__form"') :]
    form = form[: form.index("</form>")]
    assert 'action="/shop/sofas/"' in form
    assert '<input type="hidden" name="type" value="3-seater">' in form
    assert '<input type="hidden" name="type" value="l-shaped">' in form
    assert '<input type="hidden" name="price" value="-50000">' in form
    # On a clean URL the type is in the path, not a hidden field.
    clean = get(client, "/shop/sofas/3-seater/?sort=newest")
    clean_form = clean[clean.index('<form class="sort__form"') :]
    assert 'action="/shop/sofas/3-seater/"' in clean_form[: clean_form.index(">")]
    assert 'name="type"' not in clean_form[: clean_form.index("</form>")]
    assert '<option value="price_desc" selected>Price high to low</option>' in form
    assert '<label class="sort__label" for="shop-sort">Sort</label>' in form
    labels = re.findall(r'<option value="[a-z_]+"(?: selected)?>([^<]+)</option>', form)
    assert labels == ["Featured", "Price low to high", "Price high to low", "Newest"]
    # The filter form keeps the sort.
    assert '<input type="hidden" name="sort" value="price_desc">' in html


# ---------- Pages ----------


def test_page_size():
    assert sample.PER_PAGE == 21  # 3 columns x 7 rows.


@pytest.mark.django_db
def test_twenty_one_a_page(client):
    total = len(sample.sample_products())
    html = get(client, "/shop/")
    assert len(cards(html)) == 21
    assert 'class="pagination"' in html
    last = (total - 1) // 21 + 1
    html = get(client, f"/shop/?page={last}")
    assert len(cards(html)) == total - 21 * (last - 1)
    # Out of range: the last page.
    assert cards(get(client, "/shop/?page=99")) == cards(html)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "path, pages",
    [
        ("/shop/", 5),
        ("/shop/sofas/", 2),
        ("/shop/steel/", 2),
        ("/shop/wooden/", 2),
        ("/shop/kids/", 1),
        ("/shop/accessories/", 1),
        ("/shop/sofas/3-seater/", 1),
    ],
)
def test_pages_per_category(client, path, pages):
    html = get(client, path)
    if pages == 1:
        assert 'class="pagination"' not in html and "shop-showing" not in html
    else:
        assert f"Page 1 of {pages}</p>" in html
        assert len(cards(get(client, f"{path}?page={pages}"))) >= 1


@pytest.mark.django_db
@pytest.mark.parametrize(
    "path, line",
    [
        ("/shop/", "Showing 1–21 of 91 products"),
        ("/shop/?page=2", "Showing 22–42 of 91 products"),
        ("/shop/?page=5", "Showing 85–91 of 91 products"),
        ("/shop/?page=99", "Showing 85–91 of 91 products"),
        ("/shop/sofas/?page=2", "Showing 22–27 of 27 products"),
        ("/shop/steel/", "Showing 1–21 of 25 products"),
    ],
)
def test_showing_x_to_y_of_z(client, path, line):
    html = get(client, path)
    assert f'<p class="shop-showing">{line}</p>' in html
    # Under the grid, just before the page links.
    assert html.index("shop-showing") > html.index('class="card-grid shop-grid"')
    assert html.index("shop-showing") < html.index('<nav class="pagination"')


@pytest.mark.parametrize(
    "number, pages, shown",
    [
        (1, 9, "1 2 … 9"),
        (4, 9, "1 2 3 4 5 … 9"),
        (5, 9, "1 … 4 5 6 … 9"),
        (6, 9, "1 … 5 6 7 8 9"),
        (9, 9, "1 … 8 9"),
        (3, 5, "1 2 3 4 5"),
        (2, 2, "1 2"),
        (10, 20, "1 … 9 10 11 … 20"),
    ],
)
def test_page_list_with_gaps(number, pages, shown):
    from django.core.paginator import Paginator
    from django.template.loader import render_to_string
    from django.test import RequestFactory

    page = Paginator(range(pages * 21), 21).page(number)
    request = RequestFactory().get("/shop/")
    html = render_to_string("components/pagination.html", {"page_obj": page}, request=request)
    found = re.findall(
        r'<li>(?:<span class="pagination__current" aria-current="page">'
        r'<span class="visually-hidden">Page </span>(\d+)</span>'
        r'|<span class="pagination__gap" aria-hidden="true">(&hellip;)</span>'
        r'|<a href="\?page=\d+"><span class="visually-hidden">Page </span>(\d+)</a>)</li>',
        html,
    )
    text = " ".join(a or ("…" if b else c) for a, b, c in found)
    assert text == shown
    assert html.count('aria-current="page"') == 1
    assert f'<p class="pagination__summary">Page {number} of {pages}</p>' in html


@pytest.mark.django_db
def test_previous_and_next(client):
    first = get(client, "/shop/")
    assert (
        '<span class="pagination__step" aria-disabled="true"><svg' in first
        and "Previous</span>" in first
    )
    assert '<a class="pagination__step" href="?page=2" rel="next">Next' in first
    middle = get(client, "/shop/?page=3")
    assert '<a class="pagination__step" href="?page=2" rel="prev">' in middle
    assert '<a class="pagination__step" href="?page=4" rel="next">Next' in middle
    last = get(client, "/shop/?page=5")
    assert '<a class="pagination__step" href="?page=4" rel="prev">' in last
    assert "Next<svg" in last and 'rel="next"' not in last


def test_pagination_css():
    css = (Path(__file__).resolve().parents[2] / "static" / "css" / "components.css").read_text(
        encoding="utf-8"
    )
    squares = css[css.index(".pagination ul a,\n.pagination__current {") :]
    squares = squares[: squares.index("}")]
    assert "width: var(--tap-size); height: var(--tap-size); padding: 0;" in squares
    assert "border: 1px solid var(--color-line);" in css[css.index(".pagination a,") :]
    assert ".pagination__current { background: var(--color-navy);" in css
    # Phones: Previous, "Page 2 of 5", Next; the numbers from 640 px.
    assert ".pagination ul {\n  display: none;" in css
    wide = css[css.index("@media (min-width: 40em) {\n  .pagination ul") :]
    assert ".pagination ul { display: flex; }" in wide
    assert ".pagination__summary { display: none; }" in wide
    assert (
        "border-radius" not in css[css.index(".pagination {") : css.index("/* ---------- Messages")]
    )


def test_three_columns_from_1100_px():
    shop = css_text()
    grid = [line for line in shop.splitlines() if ".shop-grid {" in line]
    three = "grid-template-columns: repeat(3, minmax(0, 1fr));"
    assert grid == [
        ".shop-grid { margin-top: var(--space-5); }",
        "@media (min-width: 43.75em) { .shop-grid { " + three + " } }",
    ]
    assert "repeat(4" not in shop and "80em" not in shop


@pytest.mark.django_db
def test_page_links_keep_filters_and_sort(client):
    html = get(client, "/shop/?price=-50000&sort=price_asc")
    assert 'href="?price=-50000&amp;sort=price_asc&amp;page=2"' in html


@pytest.mark.django_db
def test_page_two_shows_the_next_products(client):
    first = cards(get(client, "/shop/"))
    second = cards(get(client, "/shop/?page=2"))
    assert first and second and not set(first) & set(second)


# ---------- Empty state ----------


@pytest.mark.django_db
def test_empty_state(client):
    html = get(client, "/shop/kids/?price=50000-")
    assert count_line(html) == "0"
    assert "No products match these filters" in html
    assert HEADING_PRODUCTS not in html
    assert '<a class="btn btn--primary" href="/shop/kids/">Clear filters</a>' in html
    empty = html[html.index('<div class="shop-empty">') :]
    links = empty[empty.index("shop-empty__links") : empty.index("</ul>")]
    for slug in ("sofas", "steel", "wooden", "accessories"):
        assert f'href="/shop/{slug}/"' in links
    assert 'href="/shop/kids/"' not in links


# ---------- SEO ----------


@pytest.mark.django_db
@pytest.mark.parametrize(
    "query, canonical, noindex",
    [
        ("", "http://testserver/shop/sofas/", False),
        ("?page=2", "http://testserver/shop/sofas/?page=2", False),
        ("?material=fabric", "http://testserver/shop/sofas/", False),
        ("?price=-50000", "http://testserver/shop/sofas/", True),
        ("?discount=10", "http://testserver/shop/sofas/", True),
        ("?type=3-seater&type=l-shaped", "http://testserver/shop/sofas/", True),
        ("?sort=newest", "http://testserver/shop/sofas/", True),
        ("?sort=price_asc&page=2", "http://testserver/shop/sofas/", True),
    ],
)
def test_canonical_and_noindex(client, query, canonical, noindex):
    html = get(client, "/shop/sofas/" + query)
    assert f'<link rel="canonical" href="{canonical}">' in html
    assert ('<meta name="robots" content="noindex, follow">' in html) is noindex
    assert html.count('<link rel="canonical"') == 1


@pytest.mark.django_db
def test_titles_and_descriptions_are_unique(client):
    titles, descriptions = set(), set()
    paths = ["/shop/", *(f"/shop/{slug}/" for slug in sample.CATEGORIES)]
    paths += [f"/shop/{c}/{s}/" for (c, s) in nav_sample.subcategories()]
    for path in paths:
        html = get(client, path)
        titles.add(re.search(r"<title>([^<]+)</title>", html).group(1))
        descriptions.add(re.search(r'<meta name="description" content="([^"]+)">', html).group(1))
    assert len(titles) == len(paths) and len(descriptions) == len(paths)


@pytest.mark.django_db
def test_breadcrumb_json_ld(client):
    html = get(client, "/shop/sofas/l-shaped/")
    data = json.loads(
        re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1)
    )
    assert data["@type"] == "BreadcrumbList"
    assert [item["name"] for item in data["itemListElement"]] == [
        "Home", "Sofas", "L-shaped sofas",
    ]  # fmt: skip
    assert [item["position"] for item in data["itemListElement"]] == [1, 2, 3]
    assert data["itemListElement"][2]["item"] == "http://testserver/shop/sofas/l-shaped/"


# ---------- Cards ----------


@pytest.mark.django_db
def test_cards(client):
    html = get(client, "/shop/kids/")
    card = html[html.index('<article class="product-card"') :]
    card = card[: card.index("</article>")]
    assert '<p class="product-card__detail">' in card
    assert "product-card__alt" in card  # The second picture.
    assert 'width="' in card and 'height="' in card  # Fixed picture size.
    assert "₹" in card
    tags = re.findall(r'<p class="product-card__tag">([^<]+)</p>', html)
    assert tags == ["Made to order"] * sum(
        1 for p in sample.sample_products() if p.category == "kids" and p.made_to_order
    )


@pytest.mark.django_db
def test_home_cards_unchanged(client, settings):
    html = get(client, "/")
    for part in (
        "product-card__detail", "product-card__alt", "product-card__tag",
        "product-card__badge", "price__save",
    ):  # fmt: skip
        assert part not in html
    # A home card without an MRP is the price alone, as before.
    database = settings.CATALOGUE_SOURCE == "database"  # the first four to buy
    name = "Three seater leatherette sofa, brown" if database else "Four seater wooden dining set"
    dining = html[html.index(f">{name}</a>") :]
    dining = dining[: dining.index("</article>")]
    assert "price__mrp" not in dining and "% off" not in dining


@pytest.mark.django_db
def test_card_shows_mrp_and_percent_off(client, samples_on):
    from core.templatetags.money import inr

    product = next(p for p in sample.sample_products() if p.mrp and p.category == "sofas")
    html = get(client, "/shop/sofas/")
    card = html[html.index(f">{product.name}</a>") :]
    card = card[: card.index("</article>")]
    start = card.index('<p class="price">')
    price = " ".join(card[start : card.index("</p>", start)].split())
    assert (
        f'<span class="price__now"><span class="visually-hidden">Price </span>{inr(product.price)}'
        f'</span> <s class="price__mrp"><span class="visually-hidden">MRP </span>{inr(product.mrp)}'
        f'</s> <span class="price__off">{product.discount}% off</span>'
    ) in price
    # No amber badge on the picture and no "Save" line on cards.
    assert "badge" not in card and "price__save" not in card and "Save " not in card


@pytest.mark.django_db
def test_card_without_mrp_is_the_price_alone(client, samples_on):
    product = next(p for p in sample.sample_products() if not p.mrp and p.category == "sofas")
    html = get(client, "/shop/sofas/")
    card = html[html.index(f">{product.name}</a>") :]
    card = card[: card.index("</article>")]
    assert "price__mrp" not in card and "price__off" not in card


def test_price_block_on_the_product_page_shows_percent_off():
    from django.template.loader import render_to_string

    large = render_to_string(
        "components/price.html", {"price": 8000, "mrp": 10000, "size": "large"}
    )
    assert '<span class="price__off">20% off</span>' in large and "price__save" not in large
    assert "price--large" in large
    card = render_to_string("components/price.html", {"price": 8000, "mrp": 10000})
    assert '<span class="price__off">20% off</span>' in card and "price__save" not in card
    # Under 1%: the struck MRP, but no "0% off".
    tiny = render_to_string("components/price.html", {"price": 9950, "mrp": 10000})
    assert "price__mrp" in tiny and "% off" not in tiny


# ---------- No invented claims ----------


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/shop/", "/shop/sofas/", "/shop/steel/?page=1"])
@pytest.mark.parametrize("show_samples", [True, False])
def test_no_invented_claims(client, settings, path, show_samples):
    """No ratings, reviews, tags or delivery promises. Discounts only from sample MRPs, and
    only while SHOW_SAMPLE_CONTENT is True (never in production)."""
    settings.SHOW_SAMPLE_CONTENT = show_samples
    html = get(client, path)
    text = re.sub(r"<[^>]+>", " ", html).lower()
    for claim in [
        "rating", "review", "bestseller", "best seller", "delivery in", "delivered in",
        "free delivery", "ships in", "only a few left", "★", "emi", " new ",
    ]:  # fmt: skip
        assert claim not in text, claim
    if not show_samples:
        assert "% off" not in text and "price__mrp" not in html


# ---------- 3D band and help ----------


@pytest.mark.django_db
def test_planner_band_while_off(client, settings):
    settings.PLANNER_ENABLED = False
    html = get(client, "/shop/sofas/")
    band = html[html.index('<div class="planner-band') :]
    band = band[: band.index("</section>")]
    assert "Opening soon" in band
    assert "Plan your space in 3D" in band
    assert 'href="/contact/"' in band
    assert "/planner" not in band


@pytest.mark.django_db
def test_planner_band_while_on(client, settings):
    settings.PLANNER_ENABLED = True
    html = get(client, "/shop/sofas/")
    band = html[html.index('<div class="planner-band') :]
    band = band[: band.index("</section>")]
    assert "Opening soon" not in band
    assert 'href="/planner/">Start designing</a>' in band


@pytest.mark.django_db
def test_help_section_under_the_listing(client):
    html = get(client, "/shop/")
    assert '<h2 id="shop-help">Not sure what fits?</h2>' in html
    assert html.index('class="planner-band') < html.index('id="shop-help"')


# ---------- Accessibility and assets ----------


@pytest.mark.django_db
def test_one_h1_and_unique_ids(client):
    html = get(client, "/shop/sofas/?type=3-seater&type=l-shaped&discount=10")
    assert html.count("<h1") == 1
    ids = re.findall(r' id="([^"]+)"', html)
    assert len(ids) == len(set(ids))
    assert 'aria-controls="shop-filters" aria-expanded="false" data-filters-open' in html
    assert 'id="shop-filters" data-filters aria-labelledby="shop-filters-title"' in html
    assert '<span class="visually-hidden">Close filters</span>' in html


@pytest.mark.django_db
def test_assets(client):
    html = get(client, "/shop/")
    assert '<link rel="stylesheet" href="/static/css/shop.css">' in html
    assert '<link rel="stylesheet" href="/static/css/motion.css">' in html
    scripts = re.findall(r'<script src="/static/js/([a-z]+)\.js" defer>', html)
    scripts = re.findall(r'<script src="/static/js/([a-z-]+)\.js" defer>', html)
    # account.js: the log in pop-up, for logged-out visitors (base.html). The slider before shop.js.
    assert scripts == ["site", "motion", "account", "price-slider", "shop"]


def test_sticky_filter_column_scrolls_on_its_own(settings):
    from pathlib import Path

    css = (Path(settings.BASE_DIR) / "static" / "css" / "shop.css").read_text(encoding="utf-8")
    desktop = css[css.index("@media (min-width: 68.75em) {\n  .shop {") :]
    column = desktop[desktop.index(".filters {") : desktop.index("}", desktop.index(".filters {"))]
    assert "position: sticky;" in column
    assert "top: calc(var(--header-fixed-height) + var(--space-4));" in column
    assert "max-height: calc(100dvh - var(--header-fixed-height) - 2 * var(--space-4));" in column
    assert "overflow-y: auto;" in column
    assert "grid-template-columns: 16.25rem minmax(0, 1fr)" in desktop  # 260 px.


def test_shop_js_panel_rules(settings):
    from pathlib import Path

    js = (Path(settings.BASE_DIR) / "static" / "js" / "shop.js").read_text(encoding="utf-8")
    assert 'event.key === "Escape"' in js
    assert 'root.classList.add("has-drawer");' in js  # The page behind does not scroll.
    assert 'panel.setAttribute("aria-modal", "true");' in js
    assert '"Show " + n + " product"' in js
    assert 'window.matchMedia("(min-width: 68.75em)")' in js
