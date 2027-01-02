"""S2 milestone 5: the listings and the menu from the database. core/tests/test_shop.py runs on
both sources too; here are the two compared, and what only real rows have."""

import io
import re
from decimal import Decimal
from unittest import mock

import pytest
from django.core.management import CommandError, call_command
from django.db import connection
from django.http import QueryDict
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.models import User
from catalog import database, publishing, sample
from catalog.database import DatabaseShop
from catalog.listing import get_shop
from catalog.models import Category, Product, ProductImage, ProductVariant
from catalog.spreadsheet import columns
from catalog.tests.factory import add_products, copy_menu, copy_samples
from core import nav_sample
from core.context_processors import _main_menu
from core.tests.test_settings import SERVER_ENV, load_settings

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def database_source(settings):
    settings.CATALOGUE_SOURCE = "database"


@pytest.fixture
def places():
    return copy_menu()


def names(client, path):
    response = client.get(path)
    assert response.status_code == 200, path
    return [card["name"] for card in response.context["listing"].page]


# ---------- The same as the samples ----------

QUERIES = [
    "", "page=2", "page=99", "sort=price_asc", "sort=price_desc", "sort=newest&page=2",
    "sort=nonsense", "price=10000-30000", "price=20000-", "price=-5000", "price=bad", "price=1-2",
    "discount=10", "discount=30&sort=price_asc", "type=lockers&type=bunk-beds",
    "type=steel&type=kids", "type=lockers&type=bunk-beds&price=5000-40000&discount=10&sort=newest",
]  # fmt: skip


def plain(listing):
    """A listing without what may differ: the pictures, and "Out of stock", which only real
    products say on their card."""
    cards = [
        {**card, "image": None, "image2": None, "tag": card["tag"].replace("Out of stock", "")}
        for card in listing.page
    ]
    numbers = (listing.page.number, listing.page.paginator.num_pages)
    return {**vars(listing), "page": (numbers, cards)}


def test_every_listing_is_the_same_on_both_sources(monkeypatch):
    prior = copy_samples()
    monkeypatch.setattr(database, "prior_prices", lambda: prior)
    real = DatabaseShop()
    found = 0
    for category in (None, *sample.CATEGORIES):
        for sub in (None, *dict(sample.sub_links(category))):
            if sub and real.is_empty(category, sub):
                continue  # its page has no listing
            for query in QUERIES:
                params = QueryDict(query)
                wanted = plain(sample.list_products(category, sub, params))
                assert plain(real.list_products(category, sub, params)) == wanted, (sub, query)
                found += wanted["total"]
    assert found > 1000


def test_the_menu_is_the_same_on_both_sources(places):
    add_products(
        {"name": "A", "category": place, "price": 5} for place in places.values() if place.parent_id
    )
    wanted = nav_sample.get_menu("/#design-3d")
    assert nav_sample.get_menu("/#design-3d", DatabaseShop().menu_tops()) == wanted
    assert [item["key"] for item in _main_menu()] == [item["key"] for item in wanted]


def test_the_mrp_is_never_a_discount(client):
    copy_samples()  # every variant has an MRP of twice its price
    html = client.get("/shop/").content.decode()
    assert "% off" not in html and "price__mrp" not in html
    assert "Discount" not in [g["label"] for g in get_shop().list_products().groups]


# ---------- Which products ----------


def test_also_in_lists_a_product_in_both_places(client, places):
    almirah, _sofa = add_products(
        [
            {"name": "Kids bunk", "category": places["steel/bunk-beds"], "price": 9000},
            {"name": "A sofa", "category": places["sofas/fabric"], "price": 9000},
        ]
    )
    almirah.also_in.add(places["kids/bunk-beds"], places["steel/cots"])
    for path in ("steel/", "steel/bunk-beds/", "steel/cots/", "kids/", "kids/bunk-beds/"):
        assert names(client, f"/shop/{path}") == ["Kids bunk"], path
    assert names(client, "/shop/") == ["Kids bunk", "A sofa"]  # once, though it is in two
    assert "No products here yet" in client.get("/shop/kids/cots-and-beds/").content.decode()
    groups = client.get("/shop/steel/?type=bunk-beds&type=cots").context["listing"].groups
    types = next(g for g in groups if g["key"] == "type")["options"]
    assert [(t["label"], t["count"]) for t in types] == [("Steel cots", 1), ("Bunk beds", 1)]
    data = client.get("/shop/steel/").context["filter_data"]
    assert data == [{"price": 9000, "type": ["bunk-beds", "cots"], "discount": 0}]


def test_what_is_left_out(client, places):
    lockers = places["steel/lockers"]
    add_products(
        {"name": name, "category": lockers, "price": 100, **more}
        for name, more in (
            ("Shown", {}),
            ("By the foot", {"unit": "rft"}),
            ("By the square foot", {"unit": "sqft"}),
            ("A set", {"unit": "set"}),
            ("Not published", {"is_active": False}),
            ("No variant", {}),
        )
    )
    variant = ProductVariant.objects.get(product__name="No variant")
    variant.is_active = False
    variant.save()
    assert names(client, "/shop/steel/lockers/") == ["Shown", "A set"]


def test_a_hidden_category(client, places, django_capture_on_commit_callbacks):
    shown, both = add_products(
        {"name": name, "category": places["steel/lockers"], "price": 100} for name in "AB"
    )
    both.also_in.add(places["kids/storage"])
    assert names(client, "/shop/") == ["A", "B"]
    with django_capture_on_commit_callbacks(execute=True):
        places["steel/lockers"].is_active = False
        places["steel/lockers"].save()
    assert client.get("/shop/steel/lockers/").status_code == 404
    assert names(client, "/shop/") == ["B"]  # still in Kids
    assert "/shop/steel/lockers/" not in client.get("/shop/").content.decode()
    with django_capture_on_commit_callbacks(execute=True):
        kids = Category.objects.get(path="kids")
        kids.is_active = False
        kids.save()
    assert client.get("/shop/kids/").status_code == 404
    assert client.get("/shop/kids/storage/").status_code == 404
    html = client.get("/shop/").content.decode()
    assert "/shop/kids/" not in html  # the menu, the drawer and the footer


@pytest.mark.parametrize(
    "path", ["lockers/", "steel/nothing/", "kids/lockers/", "STEEL/", "steel/LOCKERS/"]
)
def test_unknown_categories(client, places, path):
    assert client.get(f"/shop/{path}").status_code == 404


def test_the_real_products_dont_need_sample_content(client, places, settings):
    settings.SHOW_SAMPLE_CONTENT = False
    add_products([{"name": "Real", "category": places["steel/lockers"], "price": 5}])
    assert names(client, "/shop/") == ["Real"]


# ---------- The cards and the order ----------


def test_the_price_is_the_variant_shown_first(client, places):
    (product,) = add_products([{"name": "A", "category": places["steel/lockers"], "price": 500}])
    ProductVariant.objects.create(product=product, sku="DB-1-B", price=300, stock_qty=1)
    assert client.get("/shop/").context["listing"].page[0]["price"] == 500
    first = product.variants.get(is_default=True)
    first.is_active = False
    first.save()
    assert client.get("/shop/").context["listing"].page[0]["price"] == 300


def test_tags_and_details(client, places):
    lockers = places["steel/lockers"]
    add_products(
        [
            {"name": "In stock", "category": lockers, "price": Decimal("1499.50")},
            {"name": "Sold out", "category": lockers, "price": 100, "stock_qty": 0},
            {"name": "To order", "category": lockers, "price": 100, "track_stock": False,
             "stock_qty": 0, "size_text": "183 cm"},
        ]
    )  # fmt: skip
    cards = client.get("/shop/").context["listing"].page
    assert [card["tag"] for card in cards] == ["", "Out of stock", "Made to order"]
    assert [card["detail"] for card in cards] == ["", "", "183 cm"]
    html = client.get("/shop/").content.decode()
    assert "₹1,499.50" in html and html.count("Product photo") == 3
    assert client.get("/shop/").context["filter_data"][0]["price"] == 1499.5


def test_pictures(client, places):
    (product,) = add_products(
        [{"name": "A", "category": places["steel/lockers"], "price": 5}], pictures=3
    )
    ProductImage.objects.filter(sort_order=0).update(sizes_key="")  # not ready yet
    card = client.get("/shop/").context["listing"].page[0]
    assert f"/products/{product.pk}-1/1200.webp" in card["image"]["url"]
    assert f"/products/{product.pk}-2/1200.webp" in card["image2"]["url"]


def test_featured_products_come_first(client, places):
    add_products(
        {"name": name, "category": places["steel/lockers"], "price": 5, "is_featured": name == "C"}
        for name in "ABC"
    )
    assert names(client, "/shop/") == ["C", "A", "B"]
    assert names(client, "/shop/?sort=newest") == ["C", "B", "A"]
    assert names(client, "/shop/?sort=price_asc") == ["A", "B", "C"]


# ---------- The words on a page ----------


def test_an_empty_shop_and_an_empty_category(client, places):
    html = client.get("/shop/steel/").content.decode()
    assert "Products are coming soon" in html and "noindex" in html
    add_products([{"name": "A", "category": places["steel/lockers"], "price": 5}])
    database._clear()
    html = client.get("/shop/steel/lockers/?price=100-200").content.decode()
    assert "No products match these filters" in html


def test_an_empty_sub_category_page(client, places):
    add_products([{"name": "A", "category": places["steel/lockers"], "price": 5}])
    for query in ("", "?price=1-2&sort=price_asc", "?price_min=1000", "?page=4"):
        response = client.get(f"/shop/steel/cots/{query}")
        assert response.status_code == 200
        html = " ".join(response.content.decode().split())
        assert "<h1>Steel cots</h1>" in html and "No products here yet" in html
        assert 'content="noindex, follow"' in html
        assert 'href="/shop/steel/">See all steel furniture</a>' in html
        main = html[html.index("<main") : html.index("</main>")]
        assert 'href="/shop/"' in main and "product-card" not in main
        assert "shop-filters" not in main and "shop-filter-data" not in html
        assert "js/shop.js" not in html


def test_empty_sub_categories_are_in_no_menu_or_filter(
    client, places, django_capture_on_commit_callbacks
):
    """It comes and goes with its first and last product, however that happens."""
    locker, bed = add_products(
        {"name": name, "category": places[path], "price": 5}
        for name, path in (("Locker", "steel/lockers"), ("Bed", "steel/bunk-beds"))
    )

    def linked():
        html = client.get("/shop/steel/").content.decode()
        options = client.get("/shop/steel/").context["listing"].groups[1]
        in_filter = {option["value"] for option in options["options"]}
        in_menu = set(re.findall(r'href="/shop/steel/([^/"]+)/"', html))
        assert in_filter == in_menu
        return in_menu

    def change(act):
        with django_capture_on_commit_callbacks(execute=True):
            act()

    assert linked() == {"lockers", "bunk-beds"}
    change(lambda: locker.also_in.add(places["steel/cots"]))
    assert linked() == {"lockers", "bunk-beds", "cots"}
    change(lambda: locker.also_in.clear())
    change(lambda: publishing.hide(bed))
    assert linked() == {"lockers"}
    variant = ProductVariant.objects.create(product=bed, sku="DB-BED-2", price=5)
    variant.is_active = False
    change(variant.save)
    html = client.get("/shop/kids/").content.decode()
    assert 'href="/shop/kids/storage/"' not in html and 'href="/shop/kids/"' in html
    assert client.get("/shop/steel/?type=cots").context["listing"].chosen == []


def test_selling_stock_leaves_the_menu_in_the_cache(places, django_capture_on_commit_callbacks):
    (product,) = add_products([{"name": "A", "category": places["steel/lockers"], "price": 5}])
    variant = product.variants.get()
    with mock.patch.object(database, "_clear") as clear:
        with django_capture_on_commit_callbacks(execute=True):
            variant.stock_qty = 1
            variant.save(update_fields=["stock_qty"])
        assert not clear.called
        with django_capture_on_commit_callbacks(execute=True):
            variant.is_active = False
            variant.save(update_fields=["is_active"])
        assert clear.called


def test_page_texts(client, places):
    lockers = places["steel/lockers"]
    html = client.get("/shop/steel/lockers/").content.decode()
    assert "<title>Lockers | Steel furniture | " in html
    Category.objects.filter(pk=lockers.pk).update(
        intro="Lockers for <schools>.", seo_title="Steel lockers", seo_description="Our lockers."
    )
    Category.objects.filter(path="kids").update(intro="", seo_description="")
    database._clear()
    html = client.get("/shop/steel/lockers/").content.decode()
    assert "<title>Steel lockers | " in html and 'content="Our lockers."' in html
    assert "Lockers for &lt;schools&gt;." in html
    html = client.get("/shop/kids/").content.decode()
    assert "shop-head__intro" not in html and 'content="Shop Kids furniture online."' in html


def test_the_menu_follows_the_categories(client, django_capture_on_commit_callbacks):
    """Before QNC's list is in, a category has no sub-categories: a link without a panel."""
    steel = _main_menu()[0]
    assert (steel["label"], steel["url"], steel["groups"]) == (
        "Steel furniture", "/shop/steel/", [],
    )  # fmt: skip
    top = Category.objects.get(path="steel")
    with django_capture_on_commit_callbacks(execute=True):
        for order, (group, name) in enumerate([("B", "Two"), ("A", "One"), ("B", "Three")]):
            category = Category.objects.create(
                parent=top, name=name, slug=name.lower(), menu_group=group, menu_order=order
            )
            add_products([{"name": name, "category": category, "price": 5}])
        top.name = "Metal"
        top.save()
    metal = _main_menu()[0]
    assert (metal["label"], metal["all_label"]) == ("Metal", "Shop all Metal")
    assert [(g["heading"], [link["label"] for link in g["links"]]) for g in metal["groups"]] == [
        ("B", ["Two", "Three"]), ("A", ["One"]),
    ]  # fmt: skip
    html = client.get("/").content.decode()
    footer = html[html.index("<footer") :]
    assert '<a href="/shop/steel/">Metal</a>' in footer


def test_the_shop_works_without_the_cache(client, places):
    add_products([{"name": "A", "category": places["steel/lockers"], "price": 5}])
    with mock.patch.object(database, "cache") as broken:
        broken.get.side_effect = broken.set.side_effect = ConnectionError
        assert names(client, "/shop/steel/lockers/") == ["A"]


# ---------- Speed (docs/S2_PLAN.md section 7) ----------


def test_the_same_number_of_queries_with_50_and_1000_products(client, places):
    client.get("/shop/")  # site settings and categories are now in the cache
    subs = [place for path, place in places.items() if "/" in path]

    def count(path):
        with CaptureQueriesContext(connection) as found:
            assert client.get(path).status_code == 200
        return len(found)

    paths = ("/shop/", "/shop/steel/", "/shop/steel/lockers/", "/shop/?sort=price_asc&page=2")
    counts = []
    for wanted in (50, 1000):
        start = Product.objects.count()
        made = add_products(
            (
                {"name": f"P{n}", "category": subs[n % len(subs)], "price": 100 + n}
                for n in range(start, wanted)
            ),
            pictures=2,
        )
        made[0].also_in.add(places["kids/storage"])
        counts.append([count(path) for path in paths])
    assert counts[0] == counts[1]
    assert max(counts[0]) <= 5
    database._clear()
    with CaptureQueriesContext(connection) as found:
        client.get("/shop/")
    assert len(found) <= 8  # with nothing in the cache


# ---------- The setting ----------


def test_where_the_database_may_be_used():
    assert load_settings("dev", CATALOGUE_SOURCE="database").returncode == 0
    assert load_settings("staging", CATALOGUE_SOURCE="database", **SERVER_ENV).returncode == 0
    for name in ("dev", "staging", "prod"):
        extra = {} if name == "dev" else SERVER_ENV
        code = "from django.conf import settings; print(settings.CATALOGUE_SOURCE)"
        assert load_settings(name, code=code, **extra).stdout.strip() == "sample"
    result = load_settings("prod", CATALOGUE_SOURCE="database", **SERVER_ENV)
    assert result.returncode != 0 and "milestone 12" in result.stderr
    result = load_settings("dev", CATALOGUE_SOURCE="Database")
    assert result.returncode != 0 and 'must be "sample" or "database"' in result.stderr


def test_tests_and_the_preview_always_start_on_the_samples():
    code = "from django.conf import settings; print(settings.CATALOGUE_SOURCE)"
    result = load_settings("test", code=code, CATALOGUE_SOURCE="database")
    assert result.stdout.strip() == "sample", result.stderr


# ---------- The admin ----------


def test_top_categories_keep_their_address(client):
    client.force_login(User.objects.create_superuser("owner@example.com", "a-Long-test-passw0rd"))
    steel = Category.objects.get(path="steel")
    url = reverse("admin:catalog_category_change", args=[steel.pk])
    fields = client.get(url).context["adminform"].form.fields
    assert "slug" not in fields and "parent" not in fields and "name" in fields
    add = reverse("admin:catalog_category_add")
    data = {"name": "Garden", "slug": "garden", "sort_order": 0, "menu_order": 0}
    html = client.post(add, data).content.decode()
    assert "This field is required" in html and not Category.objects.filter(slug="garden").exists()


def test_the_spreadsheet_offers_the_preview_menu_only_while_on_the_samples(settings):
    assert columns.categories() == {}
    settings.CATALOGUE_SOURCE = "sample"
    assert "Steel furniture > Lockers" in columns.categories()


# ---------- Test products for this computer ----------


@pytest.fixture
def development(monkeypatch, settings, tmp_path):
    from core.storage import PrivateFileSystemStorage

    monkeypatch.setenv("DJANGO_SETTINGS_MODULE", "config.settings.dev")
    settings.DEBUG = settings.SHOW_SAMPLE_CONTENT = True
    settings.MEDIA_ROOT = tmp_path / "public"
    private = PrivateFileSystemStorage(location=tmp_path / "private")
    monkeypatch.setattr(ProductImage._meta.get_field("original"), "storage", private)


def test_create_test_products(client, development):
    out = io.StringIO()
    call_command("create_test_products", "--count", "2", stdout=out)
    call_command("create_test_products", "--count", "3", stdout=out)
    assert "1 test products made, 2 were there already" in out.getvalue()
    assert Product.objects.filter(is_active=True, sku__startswith="TEST-").count() == 3
    found = names(client, "/shop/")
    assert len(found) == 3 and all(name.startswith("Test ") for name in found)
    assert names(client, "/shop/kids/storage/") == []  # one is left empty


def test_create_test_products_refuses_elsewhere(development, settings):
    settings.DEBUG = False
    with pytest.raises(CommandError, match="Refused"):
        call_command("create_test_products")
    assert not Product.objects.exists()
