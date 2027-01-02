"""S2 milestone 1: categories, SKU rules, variants and price history (DATA_MODEL.md section 4)."""

import importlib
import threading
from datetime import timedelta
from decimal import Decimal

import pytest
from django.apps import apps
from django.conf import settings as django_settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, close_old_connections, connection, transaction
from django.db.models import ProtectedError
from django.utils import timezone

from catalog.models import (
    Category,
    Colour,
    PriceHistory,
    Product,
    ProductDimension,
    ProductImage,
    ProductVariant,
    SkuRegistry,
)
from catalog.price_history import set_price, sync
from catalog.skus import sku_error
from core.tests.test_settings import load_settings

pytestmark = pytest.mark.django_db


def sub_category(name="Lockers", slug="lockers", top="steel"):
    parent, _ = Category.objects.get_or_create(path=top, defaults={"slug": top, "name": top})
    found = Category.objects.filter(path=f"{top}/{slug}").first()
    return found or Category.objects.create(parent=parent, name=name, slug=slug)


def make_product(sku="QN-1", **values):
    values = {"name": f"Product {sku}", "slug": sku.lower(), "is_active": True, **values}
    return Product.objects.create(sku=sku, category=sub_category(), **values)


def make_variant(product, sku="QN-1-STD", price="1000", **values):
    return ProductVariant.objects.create(product=product, sku=sku, price=Decimal(price), **values)


def periods(variant):
    """[(price, still open)], oldest first."""
    rows = PriceHistory.objects.filter(variant=variant)
    return [(int(row.price), row.ends_at is None) for row in rows]


def refused(call, field=None, match=None):
    with pytest.raises(ValidationError, match=match) as problem:
        call()
    if field:
        assert list(problem.value.message_dict) == [field]


# ---------- Categories ----------


def test_the_five_categories_are_there():
    found = Category.objects.filter(parent=None).values_list("slug", "path", "name")
    assert list(found) == [
        ("steel", "steel", "Steel furniture"),
        ("wooden", "wooden", "Wooden furniture"),
        ("sofas", "sofas", "Sofas"),
        ("kids", "kids", "Kids furniture"),
        ("accessories", "accessories", "Accessories"),
    ]


def test_the_first_data_can_be_added_again_without_changing_it():
    Category.objects.filter(path="steel").update(name="Steel")
    module = importlib.import_module("catalog.migrations.0002_first_categories")
    module.add(apps, None)
    assert Category.objects.count() == 5
    assert Category.objects.get(path="steel").name == "Steel"


def test_slugs_are_unique_within_their_parent_only():
    steel = sub_category("Bunk beds", "bunk-beds", "steel")
    kids = sub_category("Bunk beds", "bunk-beds", "kids")
    wooden = sub_category("Wooden sofas", "wooden", "sofas")  # also a top category's slug
    assert [c.path for c in (steel, kids, wooden)] == [
        "steel/bunk-beds",
        "kids/bunk-beds",
        "sofas/wooden",
    ]
    again = Category(parent=steel.parent, name="Again", slug="bunk-beds")
    refused(again.save, "slug", "already another category")
    refused(Category(name="Steel again", slug="steel").save, "slug")


@pytest.mark.parametrize("slug", ["search", "Search"])
def test_search_is_never_a_category(slug):
    refused(Category(name="Search", slug=slug).save, "slug", "kept for a page")


def test_two_levels_at_most():
    lockers = sub_category()
    refused(Category(parent=lockers, name="Small", slug="small").save, "parent", "two levels")
    steel, kids = lockers.parent, Category.objects.get(path="kids")
    steel.parent = kids
    refused(steel.save, "parent", "sub-categories of its own")


def test_a_new_slug_moves_the_sub_categories_too():
    lockers = sub_category()
    steel = lockers.parent
    steel.slug = "metal"
    steel.save(update_fields=["slug"])
    lockers.refresh_from_db()
    assert (Category.objects.get(pk=steel.pk).path, lockers.path) == ("metal", "metal/lockers")


def test_a_category_in_use_cannot_be_deleted():
    product = make_product()
    with pytest.raises(ProtectedError):
        product.category.delete()


# ---------- SKUs ----------


@pytest.mark.parametrize("code", ["SOF-0012", "SOF-0012-GRY-3S", "A", "42", "PHX-1", "A" * 64])
def test_good_skus(code):
    assert sku_error(code) is None


@pytest.mark.parametrize(
    "code",
    ["", None, 12, "sof-0012", "SOF 12", " SOF-12", "SOF-12\n", "SOF_12", "SOF/12", "-SOF",
     "SOF-", "SOF--12", "SÓF-12", "SOF-१२", "A" * 65],
)  # fmt: skip
def test_bad_skus(code):
    assert sku_error(code)


@pytest.mark.parametrize("code", ["PH-1", "ph-1", "Ph-1", "SAMPLE-1", "sample-1", "SaMpLe-X"])
def test_reserved_prefixes_are_refused_in_any_capitals(code):
    assert "3D planner" in sku_error(code)
    refused(lambda: make_product(code), "sku", "3D planner")
    product = make_product()
    refused(lambda: make_variant(product, code), "sku", "3D planner")
    assert not SkuRegistry.objects.filter(code=code).exists()


def test_a_sku_is_unique_across_products_and_variants():
    product = make_product("QN-1")
    refused(lambda: make_variant(product, "QN-1"), "sku", "already used")
    make_variant(product, "QN-1-STD")
    refused(lambda: make_product("QN-1-STD"), "sku", "already used")
    refused(lambda: make_product("DELIVERY"), "sku", "already used")
    kinds = dict(SkuRegistry.objects.values_list("code", "kind"))
    assert kinds == {"DELIVERY": "reserved", "QN-1": "product", "QN-1-STD": "variant"}


def test_a_sku_is_never_used_again():
    make_product("QN-1").delete()
    assert not Product.objects.exists() and SkuRegistry.objects.filter(code="QN-1").exists()
    refused(lambda: make_product("QN-1"), "sku", "never used again")


def test_a_failed_save_gives_the_sku_back():
    with pytest.raises(IntegrityError), transaction.atomic():
        make_product("QN-1", slug="same")
        make_product("QN-2", slug="same")
    assert not SkuRegistry.objects.filter(code__startswith="QN-").exists()


@pytest.mark.parametrize("new", ["QN-9", "qn-1"])
def test_a_sku_never_changes(new):
    product = make_product("QN-1")
    product.sku = new
    refused(product.save, "sku", "can't be changed. It is QN-1")
    refused(product.full_clean, "sku")
    variant = make_variant(Product.objects.get())
    variant.sku = new
    refused(variant.save, "sku", "can't be changed")
    product.refresh_from_db()
    product.full_clean()  # unchanged is fine


def test_the_form_check_finds_sku_problems_too():
    make_product("QN-1")
    for code in ("QN-1", "qn-2", "PH-2"):
        product = Product(sku=code, name="New", slug="new", category=sub_category())
        refused(product.full_clean, "sku")


def test_the_register_is_permanent():
    row = SkuRegistry.objects.get(code="DELIVERY")
    for call in (
        row.save,
        row.delete,
        SkuRegistry.objects.all().delete,
        lambda: SkuRegistry.objects.update(code="X"),
    ):
        with pytest.raises(TypeError):
            call()


def test_skus_match_exactly(django_assert_num_queries):
    product = make_product()
    make_variant(product, "QN-1-GRY")
    make_variant(product, "QN-1-NVY")
    with django_assert_num_queries(1):
        found = ProductVariant.objects.by_sku(["QN-1-GRY", "qn-1-nvy", "QN-1", "QN-1-GRY ", "?"])
        assert [v.product.name for v in found.values()] == ["Product QN-1"]
    assert list(found) == ["QN-1-GRY"]
    # MySQL itself ignores capitals, which is why by_sku() checks again.
    assert ProductVariant.objects.filter(sku="qn-1-nvy").exists()
    with django_assert_num_queries(0):
        assert ProductVariant.objects.by_sku([]) == {}


# ---------- Products and variants ----------


@pytest.mark.parametrize(
    ("values", "field"),
    [
        ({"hsn_code": "9403"}, "hsn_code"),
        ({"code_type": "hsn"}, "hsn_code"),
        ({"hsn_code": "9987", "code_type": "hsn"}, "hsn_code"),
        ({"hsn_code": "94", "code_type": "hsn"}, "hsn_code"),
        ({"gst_rate": Decimal("0.18")}, "gst_rate"),
        ({"gst_rate": Decimal("101")}, "gst_rate"),
        ({"unit": "kg"}, "unit"),
    ],
)
def test_tax_details_follow_the_tax_rules(values, field):
    product = Product(sku="QN-1", name="A", slug="a", category=sub_category(), **values)
    refused(product.full_clean, field)


def test_a_product_goes_in_sub_categories():
    product = make_product(hsn_code="9403", code_type="hsn", gst_rate=Decimal("18"))
    product.full_clean()
    assert (product.unit, Product._meta.get_field("is_active").default) == ("nos", False)
    fabric = sub_category("Fabric sofas", "fabric", "sofas")
    product.also_in.add(fabric)
    assert list(fabric.also_products.all()) == [product]
    product.category = Category.objects.get(path="steel")
    refused(product.full_clean, "category", "sub-category")


def test_one_default_variant():
    product = make_product()
    first, second = make_variant(product, "QN-1-A"), make_variant(product, "QN-1-B")

    def default():
        return list(product.variants.filter(is_default=True).values_list("sku", flat=True))

    assert default() == ["QN-1-A"]  # the first one, without being told
    second.is_default = True
    second.save()
    assert default() == ["QN-1-B"]
    second.is_default = False
    second.save()
    assert default() == ["QN-1-B"]  # never none
    first.refresh_from_db()
    first.stock_qty = 5
    first.save(update_fields=["stock_qty"])
    assert default() == ["QN-1-B"]
    other = make_variant(make_product("QN-2"), "QN-2-A")
    assert other.is_default and default() == ["QN-1-B"]  # one for each product


@pytest.mark.parametrize("price", [0, -1, "0.001", "10.999", "abc", None, 99.5])
def test_prices_are_exact_amounts_above_zero(price):
    product = make_product()
    variant = make_variant(product)
    refused(lambda: set_price(variant, price), "price")
    variant.refresh_from_db()
    assert variant.price == 1000 and periods(variant) == [(1000, True)]


def test_the_mrp_is_never_below_the_price():
    variant = make_variant(make_product(), mrp=Decimal("1000"))
    variant.mrp = Decimal("999")
    refused(variant.full_clean, match="MRP can't be lower")
    with pytest.raises(IntegrityError), transaction.atomic():
        variant.save()


def test_availability():
    product = make_product()
    variant = make_variant(product)
    assert not variant.is_available  # no stock
    variant.stock_qty = 1
    assert variant.is_available
    variant.stock_qty, variant.track_stock = 0, False
    assert variant.is_available  # made to order
    variant.is_active = False
    assert not variant.is_available
    variant.is_active, product.is_active = True, False
    assert not variant.is_available


def test_a_variant_stays_with_its_product():
    variant = make_variant(make_product())
    variant.product = make_product("QN-2")
    refused(variant.save, "product", "can't move")


def test_dimensions_and_pictures_belong_to_the_same_product():
    product, other = make_product(), make_variant(make_product("QN-2"), "QN-2-A")
    for row in (
        ProductDimension(product=product, variant=other, label="Seat height", value_mm=440),
        ProductImage(product=product, variant=other, original="a.jpg"),
    ):
        refused(row.full_clean, "variant", "same product")
    # Originals are private: pages only ever get the sizes made from them.
    assert ProductImage._meta.get_field("original").storage.__class__.__name__.startswith("Private")


def test_a_colour_needs_a_real_colour():
    Colour(name="Navy", slug="navy", hex="#26364F").full_clean()
    refused(Colour(name="Navy", slug="navy", hex="navy").full_clean, "hex")


def test_the_shortcuts_round_the_rules_are_refused():
    variant = make_variant(make_product())
    for call in (
        lambda: ProductVariant.objects.update(price=1),
        lambda: ProductVariant.objects.filter(pk=variant.pk).update(is_active=False),
        lambda: ProductVariant.objects.bulk_update([variant], ["price"]),
        lambda: ProductVariant.objects.bulk_create([ProductVariant(sku="X", price=1)]),
        lambda: variant.product.variants.update(is_default=False),
        lambda: Product.objects.update(is_active=False),
        lambda: Product.objects.update(sku="X"),
    ):
        with pytest.raises(TypeError, match="skip the"), transaction.atomic():
            call()
    ProductVariant.objects.update(stock_qty=3)  # no rule to skip
    variant.refresh_from_db()
    assert (variant.stock_qty, variant.price) == (3, 1000)


# ---------- Price history ----------


def test_every_price_is_recorded_without_gaps():
    variant = make_variant(make_product())
    set_price(variant, Decimal("900"))
    variant.price = Decimal("950")
    variant.save()  # an ordinary save, as in the admin, records it too
    assert periods(variant) == [(1000, False), (900, False), (950, True)]
    rows = list(PriceHistory.objects.filter(variant=variant))
    for before, after in zip(rows, rows[1:], strict=False):
        assert before.starts_at <= before.ends_at == after.starts_at


def test_only_price_changes_are_recorded():
    variant = make_variant(make_product())
    set_price(variant, Decimal("1000.00"))
    variant.stock_qty = 4
    variant.save()
    variant.product.save()
    assert periods(variant) == [(1000, True)]


def no_gaps_or_overlaps(variant):
    rows = list(PriceHistory.objects.filter(variant=variant))
    joined = all(a.ends_at == b.starts_at for a, b in zip(rows, rows[1:], strict=False))
    return joined and [row.ends_at is None for row in rows] == [False] * (len(rows) - 1) + [True]


def test_publishing_records_the_current_prices_as_the_first_rows():
    product = make_product(is_active=False)
    first, second = make_variant(product, "QN-1-A"), make_variant(product, "QN-1-B", "2000")
    hidden = make_variant(product, "QN-1-C", is_active=False)
    set_price(first, 1)  # a typing mistake nobody could pay
    set_price(first, 1500)
    assert not PriceHistory.objects.exists()

    before = timezone.now()
    product.is_active = True
    product.save()
    assert periods(first) == [(1500, True)] and periods(second) == [(2000, True)]
    assert periods(hidden) == []
    for row in PriceHistory.objects.all():
        assert before <= row.starts_at <= timezone.now()
    hidden.is_active = True  # one variant can be switched on by itself
    hidden.save(update_fields=["is_active"])
    assert periods(hidden) == [(1000, True)]


def test_publishing_and_its_first_rows_are_saved_together(monkeypatch):
    product = make_product(is_active=False)
    variant = make_variant(product)

    def fail(*args, **kwargs):
        raise RuntimeError("the history could not be written")

    monkeypatch.setattr(PriceHistory, "save", fail)
    product.is_active = True
    with pytest.raises(RuntimeError):
        product.save()
    product.refresh_from_db()
    assert not product.is_active and periods(variant) == []


def test_hiding_and_showing_again_leaves_no_gap_or_overlap():
    product = make_product()
    variant = make_variant(product)

    def show(row, value):
        row.is_active = value
        row.save(update_fields=["is_active"])

    for row in (product, variant, product, variant):  # again and again, at the same price
        show(row, False)
        assert periods(variant) == [(1000, True)]
        show(row, True)
        assert periods(variant) == [(1000, True)]

    # Prices nobody was shown are left out; the one that returns follows straight on.
    show(product, False)
    set_price(variant, 5)
    set_price(variant, 900)
    assert periods(variant) == [(1000, True)]
    show(product, True)
    assert periods(variant) == [(1000, False), (900, True)] and no_gaps_or_overlaps(variant)
    show(variant, False)
    set_price(variant, 1100)
    show(variant, True)
    assert periods(variant) == [(1000, False), (900, False), (1100, True)]
    assert no_gaps_or_overlaps(variant)


def test_an_unsaved_price_is_not_recorded():
    variant = make_variant(make_product())
    variant.price = Decimal("5")
    variant.save(update_fields=["is_active"])
    assert periods(variant) == [(1000, True)]


def test_the_price_and_its_history_are_saved_together(monkeypatch):
    variant = make_variant(make_product())

    def fail(*args, **kwargs):
        raise RuntimeError("the history could not be written")

    monkeypatch.setattr(PriceHistory, "save", fail)
    with pytest.raises(RuntimeError):
        set_price(variant, 900)
    variant.refresh_from_db()
    assert variant.price == 1000 and periods(variant) == [(1000, True)]


def test_a_clock_put_back_never_makes_periods_overlap(monkeypatch):
    variant = make_variant(make_product())
    start = PriceHistory.objects.get().starts_at
    monkeypatch.setattr(timezone, "now", lambda: start - timedelta(hours=1))
    set_price(variant, 900)
    first, second = PriceHistory.objects.filter(variant=variant)
    assert first.starts_at == first.ends_at == second.starts_at == start


def test_history_is_permanent():
    variant = make_variant(make_product())
    row = PriceHistory.objects.get()
    row.price = 1
    for call in (
        row.save,
        row.delete,
        PriceHistory.objects.all().delete,
        lambda: PriceHistory.objects.update(price=1),
    ):
        with pytest.raises(TypeError, match="permanent"):
            call()
    with pytest.raises(ProtectedError):
        variant.delete()  # its past prices must stay: hide it instead
    set_price(variant, 900)
    with pytest.raises(TypeError, match="already closed"):
        PriceHistory.objects.filter(variant=variant).first().close(row.starts_at)


# ---------- Parallel changes, each with its own database connection ----------


def run_together(*targets):
    barrier, errors = threading.Barrier(len(targets)), []

    def run(target):
        try:
            barrier.wait(10)
            target()
        except Exception as error:  # noqa: BLE001 - checked by the test
            errors.append(error)
        finally:
            close_old_connections()
            connection.close()

    threads = [threading.Thread(target=run, args=(target,)) for target in targets]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    assert not any(thread.is_alive() for thread in threads), "a thread is stuck"
    return errors


@pytest.mark.django_db(transaction=True)
def test_parallel_price_changes_wait_for_each_other():
    variant = make_variant(make_product())

    def change(price):
        return lambda: set_price(ProductVariant.objects.get(pk=variant.pk), price)

    assert run_together(*[change(price) for price in (910, 920, 930, 940, 950, 960)]) == []
    rows = list(PriceHistory.objects.filter(variant=variant))
    assert len(rows) == 7 and [row.ends_at is None for row in rows] == [False] * 6 + [True]
    for before, after in zip(rows, rows[1:], strict=False):
        assert before.ends_at == after.starts_at
    variant.refresh_from_db()
    assert rows[-1].price == variant.price


@pytest.mark.django_db(transaction=True)
def test_parallel_saves_leave_one_default():
    product = make_product()
    skus = [f"QN-1-{letter}" for letter in "ABCD"]
    assert (
        run_together(*[lambda s=s: make_variant(product, s, is_default=True) for s in skus]) == []
    )
    assert product.variants.count() == 4 and product.variants.filter(is_default=True).count() == 1


@pytest.mark.django_db(transaction=True)
def test_parallel_products_never_share_a_sku():
    sub_category()
    errors = run_together(*[lambda n=n: make_product("QN-1", slug=f"p{n}") for n in range(4)])
    assert [type(error) for error in errors] == [ValidationError] * 3
    assert Product.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_sync_needs_a_transaction():
    with pytest.raises(RuntimeError, match="transaction"):
        sync(1)


# ---------- Nothing else changes yet ----------


def test_the_shop_still_shows_the_samples(client):
    make_variant(make_product(name="Real almirah", slug="real-almirah"), stock_qty=1)
    assert django_settings.CATALOGUE_SOURCE == "sample"
    html = client.get("/shop/steel/lockers/").content.decode()
    assert "Steel locker cabinet, grey" in html and "Real almirah" not in html
    assert client.get("/product/real-almirah/").status_code == 404


def test_the_real_catalogue_cannot_be_switched_on_yet():
    assert load_settings("dev", CATALOGUE_SOURCE="sample").returncode == 0
    result = load_settings("dev", CATALOGUE_SOURCE="database")
    assert result.returncode != 0 and "until S2 milestone 5" in result.stderr
