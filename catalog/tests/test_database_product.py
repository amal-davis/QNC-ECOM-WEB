"""S2 milestone 6: the product page and search from the database. The page tests in
core/tests/test_product_page.py and test_search.py run on both sources too; here are the two
compared, and what only real rows have."""

import json
import re
from pathlib import Path
from unittest import mock

import pytest
from django.db import connection
from django.db.models import QuerySet
from django.test.utils import CaptureQueriesContext

from catalog import database, publishing, sample, search
from catalog.database import DatabaseShop
from catalog.models import (
    Category,
    Colour,
    Material,
    Product,
    ProductDimension,
    ProductImage,
    ProductVariant,
)
from catalog.sample import SampleShop
from catalog.tests.factory import add_products, bulk, copy_menu, copy_samples
from catalog.views import product_context

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def database_source(settings):
    settings.CATALOGUE_SOURCE = "database"


@pytest.fixture
def places():
    return copy_menu()


@pytest.fixture
def locker(places):
    """A published product with nothing but what publishing needs."""
    return add_products(
        [{"name": "Locker", "slug": "locker", "category": places["steel/lockers"], "price": 5000}],
        pictures=1,
    )[0]


def get(client, path="/product/locker/"):
    response = client.get(path)
    assert response.status_code == 200, path
    return response.content.decode()


def main(html):
    return html[html.index("<main") : html.index("</main>")]


def json_ld(html):
    blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, flags=re.S)
    return {data["@type"]: data for data in map(json.loads, blocks)}


def titles(html):
    """The information sections that show."""
    return re.findall(
        r'<details class="info__item"[^>]*(?<! hidden)>\s*<summary class="info__summary">'
        r'<h2 class="info__title">([^<]+)</h2>',
        html,
    )


def add_variants(product, number, **fields):
    bulk(
        ProductVariant,
        [
            ProductVariant(
                product=product, sku=f"{product.sku}-{n}", size_label=f"{n} cm", price=5000 + n,
                stock_qty=3, sort_order=n, **fields,
            )
            for n in range(1, number + 1)
        ],
    )  # fmt: skip


# ---------- The same as the samples ----------


def test_every_product_page_is_the_same_on_both_sources(rf, settings):
    settings.SHOW_SAMPLE_CONTENT = True
    copy_samples()
    request = rf.get("/")
    for product in sample.sample_products():
        slug = product.slug
        wanted = product_context(request, slug, shop=SampleShop())
        found = product_context(request, slug, shop=DatabaseShop())
        for key in (
            "crumbs", "path", "canonical", "meta_description", "page_title", "breadcrumb_json",
            "sub_name", "related_url", "family", "has_sizes",
        ):  # fmt: skip
            assert found[key] == wanted[key], (slug, key)
        for key in (
            "sku", "description", "key_features", "care", "in_the_box", "finish", "option_label",
            "warranty", "origin", "importer",
        ):  # fmt: skip
            assert getattr(found["page"], key) == getattr(wanted["page"], key), (slug, key)
        assert [p["alt"] for p in found["pictures"]] == [p["alt"] for p in wanted["pictures"]]
        assert found["chosen"].sku == wanted["chosen"].sku, slug
        for mine, theirs in zip(found["variants"], wanted["variants"], strict=True):
            for key in ("sku", "label", "status", "url", "size_line", "rows", "drawing"):
                assert mine[key] == theirs[key], (slug, key)
            no_discount = {"mrp": "", "off": ""}
            assert mine["js"] | no_discount == theirs["js"] | no_discount, slug
        keys = ("name", "url", "price", "detail", "tag", "add_sku", "choose_url")
        assert [[card.get(k) for k in keys] for card in found["related"]] == [
            [card.get(k) for k in keys] for card in wanted["related"]
        ], slug


def test_every_search_is_the_same_on_both_sources():
    copy_samples()
    words = [
        *search.OTHER_NAMES, "sofa", "navy sofa", "3 seater", "almi", "teak", "king bed", "queen",
        "powder coated", "table", "lamp", "stl-0017-183", "SOF-001", "steel", "purple sofa", "s",
    ]  # fmt: skip
    for query in words:
        wanted = search.search(query, SampleShop())
        assert search.search(query, DatabaseShop()) == wanted, query
        singles = search.single_words(query, SampleShop())
        assert search.single_words(query, DatabaseShop()) == singles, query


# ---------- Speed ----------


def test_the_same_queries_with_1_and_12_variants(client, places):
    colour = Colour.objects.create(name="Grey", slug="grey", hex="#888888")
    steel = Material.objects.create(name="Steel", slug="steel")
    common = {"category": places["steel/lockers"], "colour": colour, "material": steel,
              "family": "locker", "price": 5000}  # fmt: skip
    one, twelve, *_ = add_products(
        ({**common, "name": f"Locker {n}", "slug": f"locker-{n}"} for n in range(12)), pictures=4
    )
    add_variants(twelve, 11)
    for product in (one, twelve):
        ProductDimension.objects.create(product=product, label="Inside", value_mm=300)
    counts = []
    for slug in ("locker-0", "locker-1"):
        get(client, f"/product/{slug}/")  # the categories and the settings go in the cache
        with CaptureQueriesContext(connection) as queries:
            html = get(client, f"/product/{slug}/")
        assert "You may also like" in html and "Also available in" in html
        counts.append(len(queries))
    assert html.count('type="radio" name="variant"') == 12
    assert counts[0] == counts[1] <= 10


def test_search_queries_once_its_index_is_ready(client, places):
    subs = [place for place in places.values() if place.parent_id]
    add_products(
        {"name": f"Locker {n}", "category": subs[n % len(subs)], "price": 1000 + n}
        for n in range(1000)
    )
    get(client, "/shop/search/?q=locker")
    with CaptureQueriesContext(connection) as queries:
        response = client.get("/shop/search/?q=locker")
    assert response.context["listing"].total == 1000
    assert len(queries) <= 6


# ---------- What opens ----------


def test_only_listed_products_have_a_page(
    client, locker, places, django_capture_on_commit_callbacks
):
    get(client)
    assert client.get("/product/LOCKER/").status_code == 404  # MySQL ignores capitals
    assert client.get("/product/three-seater-fabric-sofa-cream/").status_code == 404
    with django_capture_on_commit_callbacks(execute=True):
        publishing.hide(locker)
    assert client.get("/product/locker/").status_code == 404
    with django_capture_on_commit_callbacks(execute=True):
        publishing.publish(locker)
    get(client)
    Product.objects.update(unit="sqft")
    assert client.get("/product/locker/").status_code == 404


def test_a_hidden_main_category(client, locker, places, django_capture_on_commit_callbacks):
    """The page moves to another category that lists the product, or goes with the listing."""
    lockers = places["steel/lockers"]
    with django_capture_on_commit_callbacks(execute=True):
        lockers.is_active = False
        lockers.save()
    assert client.get("/product/locker/").status_code == 404
    with django_capture_on_commit_callbacks(execute=True):
        locker.also_in.add(places["kids/storage"])
    html = get(client)
    assert 'href="/shop/kids/storage/"' in html and "/shop/steel/lockers/" not in html


def test_samples_off_still_shows_real_products(client, locker, settings):
    settings.SHOW_SAMPLE_CONTENT = False
    assert "Locker" in main(get(client))


# ---------- Variants ----------


def test_the_variant_shown_first(client, locker):
    first = locker.variants.get()
    add_variants(locker, 3)
    html = get(client)
    assert f'value="{first.sku}" checked' in html
    assert f'value="{locker.sku}-2" checked' in get(
        client, f"/product/locker/?variant={locker.sku}-2"
    )
    # A sold-out, hidden or unknown one gives the default, on the card as well.
    ProductVariant.objects.filter(sku=f"{locker.sku}-2").update(stock_qty=0)
    variant = ProductVariant.objects.get(sku=f"{locker.sku}-3")
    variant.is_active = False
    variant.save()
    for asked in ("2", "3", "9", ""):
        html = get(client, f"/product/locker/?variant={locker.sku}-{asked}")
        assert f'value="{first.sku}" checked' in html
    assert f'value="{locker.sku}-2" disabled' in html and f"{locker.sku}-3" not in html
    ProductVariant.objects.filter(pk=first.pk).update(stock_qty=0)
    html = get(client)
    assert f'value="{locker.sku}-1" checked' in html and "In stock" in html
    card = client.get("/shop/").context["listing"].page[0]
    assert card["price"] == 5001 and card["tag"] == ""


def test_choice_labels(client, locker, places):
    only = locker.variants.get()
    ProductVariant.objects.filter(pk=only.pk).update(size_label="Small")
    assert "data-options" not in main(get(client))  # nothing to choose
    grey, blue = (
        Colour.objects.create(name=name, slug=name.lower(), hex="#888888")
        for name in ("Grey", "Blue")
    )
    ProductVariant.objects.filter(pk=only.pk).update(colour=grey)
    add_variants(locker, 1, colour=blue)
    html = get(client)
    assert "Option: <span data-option-chosen>Small</span>" in html and ">1 cm" in html
    # Sizes that don't tell them apart: the colours, until the names do.
    ProductVariant.objects.update(size_label="Small")
    page = DatabaseShop().product_page("locker")
    assert [v.label for v in page.variants] == ["Grey", "Blue"]
    ProductVariant.objects.filter(pk=only.pk).update(colour=blue)
    page = DatabaseShop().product_page("locker")
    assert [v.label for v in page.variants] == ["Blue Small", "Blue Small"]


def test_made_to_order_days_only_from_the_data(client, locker):
    ProductVariant.objects.update(track_stock=False, stock_qty=0)
    assert "confirm the delivery date after your order" in main(get(client))
    ProductVariant.objects.update(lead_time_days=21)
    assert "Ready about 21 days after your order." in main(get(client))


def test_an_mrp_is_never_a_discount(client, locker):
    ProductVariant.objects.update(mrp=9000)
    html = get(client)
    assert "price__mrp" not in html and "% off" not in html and "9,000" not in html


# ---------- Pictures ----------


def test_pictures_and_the_zoom(client, locker):
    page = DatabaseShop().product_page("locker")
    (picture,) = page.pictures
    html = get(client)
    gallery = html[
        html.index('<div class="gallery"') : html.index('<div class="product__details">')
    ]
    base = f"/media/products/{locker.pk}-0"
    assert f'data-zoom-src="{base}/2000.webp" data-zoom-width="2000"' in gallery
    assert gallery.count("2000.") == 1  # the 2000 px file is only for the zoom
    assert f'<source type="image/avif" srcset="{base}/400.avif 400w' in gallery
    assert f'src="{base}/1200.webp"' in gallery
    viewer = html[html.index('<dialog class="viewer"') :]
    assert f'src="{base}/1200.webp" data-viewer-full="{base}/2000.webp"' in viewer
    assert f'<meta property="og:image" content="http://testserver{base}/1200.jpg">' in html
    assert json_ld(html)["Product"]["image"] == [f"http://testserver{base}/1200.jpg"]
    assert picture["alt"] == "Locker"
    script = Path("static/js/product.js").read_text(encoding="utf-8")
    assert 'img.getAttribute("data-viewer-full")' in script and "sharpen(picture());" in script
    # A smaller photo has no larger file to zoom with.
    ProductImage.objects.update(widths=[400, 800, 1200])
    html = get(client)
    assert f'data-zoom-src="{base}/1200.webp"' in html and "data-viewer-full" not in html


def test_no_pictures(client, locker):
    ProductImage.objects.update(sizes_key="")
    html = get(client)
    assert main(html).count("Product photo") == 2  # the box, and its label
    assert "<dialog" not in main(html) and "og:image" not in html
    assert "image" not in json_ld(html)["Product"]
    assert "data-gallery" not in html


def test_pictures_of_a_hidden_variant_stay_out(client, locker):
    add_variants(locker, 1)
    variant = ProductVariant.objects.get(sku=f"{locker.sku}-1")
    ProductImage.objects.create(
        product=locker, variant=variant, sizes_key="v", widths=[1200], sort_order=-1, status="ready"
    )
    assert len(DatabaseShop().product_page("locker").pictures) == 2
    photo = ProductImage.objects.exclude(variant=None).get()
    ProductImage.objects.create(
        product=locker, variant=variant, sizes_key="v2", widths=[1200], sort_order=9, status="ready"
    )
    # The first of its own photos, in the order of the gallery.
    assert [v.picture for v in DatabaseShop().product_page("locker").variants] == [None, 0]
    photo.sort_order = 5
    photo.save()
    assert [v.picture for v in DatabaseShop().product_page("locker").variants] == [None, 1]
    # A photo whose sizes are not ready yet is not in the gallery, so it can't be jumped to.
    ProductImage.objects.filter(variant=variant).update(sizes_key="")
    assert [v.picture for v in DatabaseShop().product_page("locker").variants] == [None, None]
    ProductImage.objects.filter(variant=variant).update(sizes_key="v")
    variant.is_active = False
    variant.save()
    page = DatabaseShop().product_page("locker")
    assert len(page.pictures) == 1 and [v.picture for v in page.variants] == [None]
    assert "/v/" not in get(client, "/shop/")


# ---------- Sections and sizes ----------


def test_blank_sections_are_hidden(client, locker, settings):
    settings.SHOW_SAMPLE_CONTENT = True
    html = get(client)
    assert titles(main(html)) == ["Delivery", "Returns and warranty"]  # the shop's policy links
    for gone in ("For the client", "product__summary", "None", "0 cm", "<dt>"):
        assert gone not in main(html), gone
    assert "data-size-line hidden></p>" in html
    product = json_ld(html)["Product"]
    assert set(product) == {"@context", "@type", "name", "sku", "image", "offers"}
    assert product["offers"][0]["price"] == "5000.00"
    assert '<meta name="description" content="Locker. Lockers, Steel furniture.">' in html


def test_every_section(client, locker):
    Product.objects.filter(pk=locker.pk).update(
        short_description="A locker.", description="First.\n\nSecond <b>.", key_features="A\n\nB",
        in_the_box="Keys", care_instructions="Wipe it.", finish="Matt", country_of_origin="India",
        importer="Someone\nSome street", warranty="Test warranty", returns_note="Test returns",
        seo_title="Steel locker", seo_description="Our locker", width_mm=905, depth_mm=480,
        height_mm=1830,
        material=Material.objects.create(name="Steel", slug="steel"),
    )  # fmt: skip
    html = get(client)
    assert titles(main(html)) == [
        "Description", "Key features", "Dimensions", "Material and care", "Delivery",
        "Returns and warranty", "Product details",
    ]  # fmt: skip
    assert "<p>First.</p><p>Second &lt;b&gt;.</p>" in html
    assert "Steel · 90.5 × 48 × 183 cm" in html and "W 90.5 cm" in html
    assert "Someone<br>Some street" in html and "<p>Test returns</p>" in html
    assert "<title>Steel locker | " in html
    assert '<meta name="description" content="Our locker">' in html
    assert json_ld(html)["Product"]["description"] == "A locker."
    assert "brand" not in json_ld(html)["Product"]


def test_sizes_that_are_partly_known(client, locker):
    add_variants(locker, 1, width_mm=900, height_mm=1800)
    html = get(client)
    # The default has none: the section is there for the other variant, but hidden.
    assert "data-dims-section hidden" in html
    other = get(client, f"/product/locker/?variant={locker.sku}-1")
    assert "data-dims-section>" in other
    rows = re.findall(r'<th scope="row">([^<]+)</th><td>([^<]+)</td>', other)
    assert rows == [("Width", "90 cm"), ("Height", "180 cm")]
    assert "dims__drawing" not in other  # a drawing needs all three
    assert "data-size-line hidden" in other
    ProductDimension.objects.create(product=locker, label="Seat height", value_mm=440)
    ProductDimension.objects.create(
        product=locker, variant=ProductVariant.objects.get(sku=f"{locker.sku}-1"),
        label="Seat height", value_mm=455,
    )  # fmt: skip
    page = DatabaseShop().product_page("locker")
    assert [v.dimensions for v in page.variants] == [[("Seat height", 440)], [("Seat height", 455)]]


# ---------- Other products ----------


def test_also_available_in(client, places):
    grey, blue = (
        Colour.objects.create(name=name, slug=name.lower(), hex=code)
        for name, code in (("Grey", "#888888"), ("Blue", "#0000ff"))
    )
    common = {"category": places["steel/lockers"], "price": 5, "family": "locker"}
    add_products(
        [
            {**common, "name": "Locker grey", "slug": "grey", "colour": grey},
            {**common, "name": "Locker blue", "slug": "blue", "colour": blue},
            {**common, "name": "Locker plain", "slug": "plain"},
            {**common, "name": "Locker hidden", "slug": "hidden", "is_active": False},
            {**common, "name": "Alone", "slug": "alone", "family": ""},
        ]
    )
    html = get(client, "/product/grey/")
    assert re.findall(r'<a class="colour[^"]*" href="([^"]+)"', html) == [
        "/product/grey/", "/product/blue/", "/product/plain/",
    ]  # fmt: skip
    assert "background-color: #0000ff" in html and 'title="Locker plain"' in html
    assert "Also available in" not in get(client, "/product/alone/")


def test_related_products(client, locker, places):
    lockers, cots = places["steel/lockers"], places["steel/cots"]
    rows = [{"name": f"More {n}", "category": lockers, "price": 5} for n in range(8)]
    rows[5]["is_featured"] = True
    rows[6]["stock_qty"] = 0
    *_, also = add_products([*rows, {"name": "Also", "category": cots, "price": 5}])
    also.also_in.add(lockers)
    add_variants(Product.objects.get(name="More 0"), 1)
    cards = client.get("/product/locker/").context["related"]
    assert [card["name"] for card in cards] == [
        "More 5", "More 0", "More 1", "More 2", "More 3", "More 4", "More 7", "Also",
    ]  # fmt: skip
    assert [bool(card.get("choose_url")) for card in cards][:3] == [False, True, False]
    assert cards[2]["add_sku"].endswith("-STD")
    assert "You may also like" not in get(client, f"/product/{also.slug}/")  # the only cot


# ---------- Search ----------


def found(query):
    return search.search(search.clean(query)).slugs


def test_search_follows_every_change(locker, places, django_capture_on_commit_callbacks):
    def change(act):
        with django_capture_on_commit_callbacks(execute=True):
            act()

    def save(row, **fields):
        for name, value in fields.items():
            setattr(row, name, value)
        row.save()

    assert found("locker") == ["locker"] and found("cabinet") == []
    change(lambda: save(locker, name="Cabinet"))
    assert found("cabinet") == ["locker"]
    teak = Material(name="Teak", slug="teak")
    change(lambda: (teak.save(), save(locker, material=teak)))
    assert found("teak") == ["locker"]
    change(lambda: save(teak, name="Mango wood"))
    assert found("teak") == [] and found("mango") == ["locker"]
    change(lambda: save(locker.variants.get(), size_label="Queen"))
    assert found("queen") == ["locker"]
    change(lambda: locker.also_in.add(places["kids/storage"]))
    assert found("kids") == ["locker"]
    change(lambda: save(places["steel/lockers"], name="Safes"))
    assert found("safe") == ["locker"]
    change(lambda: publishing.hide(locker))
    assert found("cabinet") == []


def test_a_sale_keeps_the_index(locker, django_capture_on_commit_callbacks):
    variant = locker.variants.get()
    with mock.patch.object(database, "_clear_search") as clear:
        for fields, cleared in ((["stock_qty"], False), (["size_label"], True)):
            with django_capture_on_commit_callbacks(execute=True):
                variant.save(update_fields=fields)
            assert clear.called is cleared


def test_an_index_that_is_a_moment_old(client, locker):
    """A product hidden since is not shown, and nothing breaks."""
    assert found("locker") == ["locker"]
    QuerySet(Product).filter(pk=locker.pk).update(is_active=False)  # without the signals
    assert found("locker") == ["locker"]  # still in the index
    html = get(client, "/shop/search/?q=locker")
    assert "No products found for" in html


def test_search_without_the_cache(client, locker):
    broken = mock.Mock(side_effect=ConnectionError("no cache"))
    with mock.patch.multiple(database.cache, add=broken, get=broken, set=broken):
        assert found("locker") == ["locker"]
        Product.objects.update(name="Cabinet")
        assert found("cabinet") == ["locker"]


def test_skus_of_any_shape(client, places):
    names = ("SOF-12-GRY", "3D-100", "TABLE", "AB12")
    add_products(
        {"sku": sku, "name": f"Thing {n}", "slug": f"thing-{n}", "category": places["steel/cots"],
         "variants": [{"sku": f"{sku}-V", "price": 5}]}
        for n, sku in enumerate(names)
    )  # fmt: skip
    assert found("sof-12") == ["thing-0"] and found("sof12gryv") == ["thing-0"]
    html = get(client, "/shop/search/?q=3d-100-v")
    assert 'href="/product/thing-1/?variant=3D-100-V"' in html
    html = get(client, "/shop/search/?q=3D-100")
    assert 'href="/product/thing-1/"' in html
    assert found("3d-1") == []  # the start of a SKU only with letters, then a digit
    assert found("table") == []  # letters alone are a word


def test_the_search_page_links_to_real_categories(
    client, places, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        kids = Category.objects.get(path="kids")
        kids.is_active = False
        kids.save()
    html = main(get(client, "/shop/search/?q="))
    assert 'href="/shop/steel/">Steel furniture</a>' in html and "/shop/kids/" not in html
