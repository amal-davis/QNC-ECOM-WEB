"""S2 milestone 3: the product admin, and putting products on the website."""

import io
from decimal import Decimal

import pytest
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.urls import reverse
from PIL import Image

from accounts.models import User
from catalog import product_pictures, publishing
from catalog.models import (
    Category,
    Colour,
    Material,
    PriceHistory,
    Product,
    ProductImage,
    ProductVariant,
)
from core.storage import PrivateFileSystemStorage

pytestmark = pytest.mark.django_db
LIST = "admin:catalog_product_changelist"


def jpg(side=1200, colour="red"):
    out = io.BytesIO()
    Image.new("RGB", (side, side), colour).save(out, "JPEG")
    return out.getvalue()


@pytest.fixture(autouse=True)
def folders(tmp_path, settings, monkeypatch):
    settings.MEDIA_ROOT = tmp_path / "public"
    private = PrivateFileSystemStorage(location=tmp_path / "private")
    monkeypatch.setattr(ProductImage._meta.get_field("original"), "storage", private)
    monkeypatch.setattr(product_pictures, "start", lambda pk: None)


@pytest.fixture
def owner(client):
    client.force_login(User.objects.create_superuser("owner@example.com", "a-Long-test-passw0rd"))
    return client


@pytest.fixture
def lockers():
    return Category.objects.create(
        parent=Category.objects.get(path="steel"), name="Lockers", slug="lockers"
    )


@pytest.fixture
def product(lockers):
    """Ready to be shown."""
    made = Product.objects.create(
        sku="QN-1", name="Steel locker", slug="steel-locker", category=lockers,
        hsn_code="9403", code_type="hsn", gst_rate=18, width_mm=455,
    )  # fmt: skip
    ProductVariant.objects.create(product=made, sku="QN-1-STD", price=1000, stock_qty=5)
    add_picture(made)
    return made


def add_picture(product, ready=True):
    image = ProductImage.objects.create(
        product=product, original=ContentFile(jpg(), "a.jpg"), alt_text="The front"
    )
    if ready:
        ProductImage.objects.filter(pk=image.pk).update(
            sizes_key=f"{image.pk}-abc", widths=[400, 800, 1200], status="ready"
        )
    return image


def url(product=None):
    if product is None:
        return reverse("admin:catalog_product_add")
    return reverse("admin:catalog_product_change", args=[product.pk])


def page_data(response):
    """What the browser would send back from this page, as {name: value}."""
    data = {}

    def add(form):
        for bound in form:
            value = bound.value()
            if bound.name == "original" or value is None or value is False:
                continue
            if isinstance(value, (list, tuple)):
                value = [getattr(v, "pk", v) for v in value]
            data[bound.html_name] = "on" if value is True else value

    add(response.context["adminform"].form)
    for inline in response.context["inline_admin_formsets"]:
        add(inline.formset.management_form)
        for form in inline.formset.forms:
            add(form)
    return data


def send(client, product=None, button="_save", **changes):
    """Open the page, change these fields and press a button. None leaves a field out."""
    address = url(product)
    data = page_data(client.get(address)) | changes
    data = {k: v for k, v in data.items() if v is not None}
    return client.post(address, {**data, button: "1"}, follow=True)


def errors(response):
    found = []
    if "adminform" in (response.context or {}):
        found += [e for es in response.context["adminform"].form.errors.values() for e in es]
        for inline in response.context["inline_admin_formsets"]:
            found += inline.formset.non_form_errors()
            found += [e for form in inline.formset.forms for es in form.errors.values() for e in es]
    return " ".join(found)


def said(response):
    return " ".join(str(message) for message in response.context["messages"])


PUBLISH = "catalog_product_save_and_publish"
HIDE = "catalog_product_save_and_hide"
ARCHIVE = "catalog_product_save_and_archive"
RESTORE = "catalog_product_save_and_restore"


# ---------- The rules for publishing ----------


def test_a_complete_product_can_be_published(product):
    assert publishing.problems(product) == []
    publishing.publish(product)
    product.refresh_from_db()
    assert product.is_active
    assert list(PriceHistory.objects.values_list("price", flat=True)) == [1000]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"hsn_code": "", "code_type": ""}, "Fill in the tax code"),
        ({"code_type": ""}, "Fill in the tax code"),
        ({"gst_rate": None}, "Fill in the GST rate"),
        ({"unit": ""}, "Choose the unit"),
    ],
)
def test_each_missing_detail_stops_it(product, change, message):
    for name, value in change.items():
        setattr(product, name, value)
    product.save()
    with pytest.raises(ValidationError) as found:
        publishing.publish(product)
    assert len(found.value.messages) == 1 and message in found.value.messages[0]
    product.refresh_from_db()
    assert not product.is_active and not PriceHistory.objects.exists()


def test_a_rate_of_zero_is_a_rate(product):
    product.gst_rate = 0
    product.save()
    assert publishing.problems(product) == []


@pytest.mark.parametrize(
    ("status", "message"),
    [(None, "Add a picture"), ("waiting", "still being prepared"), ("failed", "Upload it again")],
)
def test_it_needs_a_ready_picture(product, status, message):
    if status:
        product.images.update(sizes_key="", status=status)
    else:
        product.images.all().delete()
    assert [message in text for text in publishing.problems(product)] == [True]


def test_it_needs_an_active_variant(product):
    variant = product.variants.get()
    variant.is_active = False
    variant.save()
    assert publishing.problems(product) == ["Add a variant, or tick Active on one."]


def test_all_the_problems_are_told_at_once(lockers):
    empty = Product.objects.create(sku="QN-2", name="B", slug="b", category=lockers)
    with pytest.raises(ValidationError) as found:
        publishing.publish(empty)
    assert len(found.value.messages) == 4


def test_archiving_hides_and_keeps_everything(product):
    publishing.publish(product)
    publishing.archive(product)
    product.refresh_from_db()
    assert product.archived_at and not product.is_active
    assert product.variants.exists() and PriceHistory.objects.count() == 1
    with pytest.raises(ValidationError, match="out of the archive first"):
        publishing.publish(product)
    publishing.restore(product)
    product.refresh_from_db()
    assert product.archived_at is None and not product.is_active
    publishing.publish(product)
    assert PriceHistory.objects.count() == 1


def test_the_database_refuses_an_archived_product_on_the_website(product):
    publishing.archive(product)
    product.is_active = True
    with pytest.raises(IntegrityError), transaction.atomic():
        product.save()
    with pytest.raises(TypeError, match="archived_at"):
        Product.objects.update(archived_at=None)


# ---------- The product page ----------


def test_adding_a_product_with_its_parts(owner, lockers):
    steel = Material.objects.create(name="Steel", slug="steel")
    response = send(
        owner,
        sku="QN-5", name="Tall locker", slug="tall-locker", category=lockers.pk, material=steel.pk,
        width_mm="45.5", hsn_code="9403", code_type="hsn", gst_rate="18",
        **{
            "variants-0-sku": "QN-5-STD", "variants-0-price": "1499.50",
            "variants-0-stock_qty": "3",
            "images-TOTAL_FORMS": "2",
            "images-0-original": SimpleUploadedFile("a.jpg", jpg()), "images-0-sort_order": "0",
            "images-1-original": SimpleUploadedFile("b.jpg", jpg(colour="blue")),
            "images-1-sort_order": "0",
            "dimensions-TOTAL_FORMS": "1", "dimensions-0-label": "Shelf",
            "dimensions-0-value_mm": "40", "dimensions-0-sort_order": "0",
        },
    )  # fmt: skip
    assert "adminform" not in response.context, errors(response)
    product = Product.objects.get()
    assert (product.width_mm, product.is_active, product.material) == (455, False, steel)
    variant = product.variants.get()
    assert (variant.price, variant.stock_qty, variant.is_default) == (Decimal("1499.50"), 3, True)
    assert product.dimensions.get().value_mm == 400
    assert list(product.images.values_list("sort_order", flat=True)) == [0, 1]


def test_the_page_opens_and_never_links_to_an_original(owner, product):
    html = owner.get(url(product)).content.decode()
    assert "originals" not in html and "private" not in html
    assert f"/media/products/{product.images.get().sizes_key}/400.webp" in html
    assert 'value="45.5"' in html and "Width (cm)" in html and "(mm)" not in html
    assert "It is ready to be shown" in html


def test_saving_without_changes_changes_nothing(owner, product):
    before = [list(m.objects.values()) for m in (ProductVariant, ProductImage)]
    response = send(owner, product)
    assert "adminform" not in response.context, errors(response)
    assert before == [list(m.objects.values()) for m in (ProductVariant, ProductImage)]


def test_skus_are_read_only_after_creation(owner, product):
    data = page_data(owner.get(url(product)))
    assert "sku" not in data
    send(owner, product, sku="QN-9", **{"variants-0-sku": "QN-9-STD"})
    product.refresh_from_db()
    assert product.sku == "QN-1" and product.variants.get().sku == "QN-1-STD"


@pytest.mark.parametrize("sku", ["qn-7", "QN 7", "PH-7", "QN-1"])
def test_a_wrong_sku_is_explained(owner, product, sku):
    response = send(owner, sku=sku, name="X", slug="x", category=product.category_id)
    assert (
        "capital letters" in errors(response)
        or "start with PH-" in errors(response)
        or ("already" in errors(response))
    )
    assert Product.objects.count() == 1


def test_a_variant_cannot_have_the_products_sku(owner, lockers):
    values = {"variants-0-sku": "QN-5", "variants-0-price": "10"}
    response = send(owner, sku="QN-5", name="X", slug="x", category=lockers.pk, **values)
    assert "QN-5-STD" in errors(response) and not Product.objects.exists()


def test_a_price_change_is_recorded(owner, product):
    publishing.publish(product)
    send(owner, product, **{"variants-0-price": "900"})
    rows = PriceHistory.objects.order_by("pk").values_list("price", "ends_at")
    assert [(price, ends is None) for price, ends in rows] == [(1000, False), (900, True)]


def test_price_and_mrp_change_together(owner, product):
    send(owner, product, **{"variants-0-price": "1000", "variants-0-mrp": "1200"})
    send(owner, product, **{"variants-0-price": "500", "variants-0-mrp": "600"})
    variant = product.variants.get()
    assert (variant.price, variant.mrp) == (500, 600)
    response = send(owner, product, **{"variants-0-price": "700"})
    assert "MRP can't be lower" in errors(response)


def test_stock_sold_while_the_page_was_open_is_kept(owner, product):
    data = page_data(owner.get(url(product))) | {"variants-0-price": "900", "_save": "1"}
    real = ProductVariant.save

    def sell_first(variant, *args, **kwargs):
        ProductVariant.objects.filter(pk=variant.pk).update(stock_qty=4)  # an order
        return real(variant, *args, **kwargs)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(ProductVariant, "save", sell_first)
        owner.post(url(product), data)
    variant = product.variants.get()
    assert (variant.price, variant.stock_qty) == (900, 4)


def test_the_variant_shown_first(owner, product):
    other = ProductVariant.objects.create(product=product, sku="QN-1-B", price=2000)
    send(owner, product, **{"variants-1-is_default": "on"})
    other.refresh_from_db()
    assert other.is_default and product.variants.filter(is_default=True).count() == 1
    response = send(owner, product, **{"variants-1-is_default": None})
    assert "must be shown first" in errors(response)


def test_bad_pictures_are_refused_in_the_form(owner, product):
    changes = {"images-TOTAL_FORMS": "2", "images-1-sort_order": "0"}
    for data, text in ((jpg(900), "at least 1200"), (b"\0\0\0\x18ftypheic" + b"\0" * 99, "HEIC")):
        file = SimpleUploadedFile("x.jpg", data)
        response = send(owner, product, **changes, **{"images-1-original": file})
        assert text in errors(response)
    assert product.images.count() == 1


@pytest.mark.parametrize(
    ("value", "text"), [("45.55", "one decimal"), ("0", "more than 0"), ("-3", "more than 0")]
)  # noqa: E501
def test_sizes_are_checked(owner, product, value, text):
    assert text in errors(send(owner, product, width_mm=value))


def test_only_sub_categories_are_offered(owner, product):
    form = owner.get(url(product)).context["adminform"].form
    for name in ("category", "also_in"):
        assert list(form.fields[name].queryset) == [product.category]


def test_a_variant_of_another_product_cannot_be_chosen_for_a_picture(owner, product, lockers):
    other = Product.objects.create(sku="QN-2", name="B", slug="b", category=lockers)
    variant = ProductVariant.objects.create(product=other, sku="QN-2-STD", price=5)
    assert "valid choice" in errors(send(owner, product, **{"images-0-variant": variant.pk}))


# ---------- The buttons ----------


def buttons(client, product):
    return [item.path for item in client.get(url(product)).context["actions_submit_line"]]


def test_the_buttons_fit_the_state(owner, product):
    assert buttons(owner, product) == ["save_and_publish", "save_and_archive"]
    response = send(owner, product, button=PUBLISH)
    assert "is on the website" in said(response)
    assert response.redirect_chain == [(url(product), 302)]
    assert buttons(owner, product) == ["save_and_hide", "save_and_archive"]
    assert "is hidden" in said(send(owner, product, button=HIDE))
    assert "in the archive" in said(send(owner, product, button=ARCHIVE))
    assert buttons(owner, product) == ["save_and_restore"]
    assert "out of the archive" in said(send(owner, product, button=RESTORE))
    product.refresh_from_db()
    assert not product.is_active and product.archived_at is None
    history = owner.get(reverse("admin:catalog_product_history", args=[product.pk]))
    assert "is on the website." in history.content.decode()  # who did it, and when


def test_publishing_saves_first_and_says_what_is_missing(owner, product):
    product.images.all().delete()
    response = send(owner, product, button=PUBLISH, name="New name", gst_rate="")
    text = said(response)
    assert "Your changes are saved" in text
    assert "Fill in the GST rate." in text and "Add a picture." in text
    product.refresh_from_db()
    assert product.name == "New name" and not product.is_active
    html = response.content.decode()
    assert "Before it can be shown" in html and "<li>Add a picture.</li>" in html


def test_publishing_counts_what_is_saved_with_it(owner, product):
    """The last missing details are filled in and the button pressed, all at once."""
    variant = product.variants.get()
    variant.is_active = False
    variant.save()
    product.gst_rate = None
    product.save()
    send(owner, product, button=PUBLISH, gst_rate="18", **{"variants-0-is_active": "on"})
    product.refresh_from_db()
    assert product.is_active


def test_a_shown_product_must_stay_complete(owner, product):
    publishing.publish(product)
    for changes, text in (
        ({"gst_rate": ""}, "needs a GST rate"),
        ({"hsn_code": "", "code_type": ""}, "needs a tax code"),
        ({"variants-0-is_active": None}, "one variant must be active"),
        ({"images-0-DELETE": "on"}, "one ready picture must stay"),
    ):
        assert text in errors(send(owner, product, **changes)), text
    product.refresh_from_db()
    assert product.is_active and publishing.problems(product) == []
    assert "slug" not in page_data(owner.get(url(product)))


def test_products_cannot_be_deleted(owner, product):
    assert owner.get(reverse("admin:catalog_product_delete", args=[product.pk])).status_code == 403
    send(owner, product, **{"variants-0-DELETE": "on"})
    assert product.variants.exists()


# ---------- The list ----------


def listed(client, **query):
    response = client.get(reverse(LIST), query)
    assert response.status_code == 200
    return {p.sku for p in response.context["cl"].result_list}


def test_the_list_search_and_filters(owner, product, lockers):
    beds = Category.objects.create(parent=lockers.parent, name="Bunk beds", slug="bunk-beds")
    other = Product.objects.create(
        sku="QN-2", name="Bunk bed", slug="b", category=beds,
        colour=Colour.objects.create(name="Navy", slug="navy", hex="#26364F"),
    )  # fmt: skip
    ProductVariant.objects.create(product=other, sku="QN-2-XL", price=124999)
    old = Product.objects.create(sku="QN-3", name="Old", slug="c", category=beds)
    publishing.archive(old)
    publishing.publish(product)

    assert listed(owner) == {"QN-1", "QN-2"}
    for query, wanted in (
        ({"state": "shown"}, {"QN-1"}),
        ({"state": "hidden"}, {"QN-2"}),
        ({"state": "archived"}, {"QN-3"}),
        ({"state": "all"}, {"QN-1", "QN-2", "QN-3"}),
        ({"stock": "out"}, {"QN-2"}),
        ({"stock": "order"}, set()),
        ({"missing": "tax"}, {"QN-2"}),
        ({"missing": "picture"}, {"QN-2"}),
        ({"category__id__exact": beds.pk}, {"QN-2"}),
        ({"q": "QN-2-XL"}, {"QN-2"}),
        ({"q": "locker"}, {"QN-1"}),
        ({"q": "bunk"}, {"QN-2"}),
    ):
        assert listed(owner, **query) == wanted, query
    html = owner.get(reverse(LIST)).content.decode()
    assert "₹1,24,999" in html and "1 out of stock" in html and "3 things to do" in html


def test_the_list_makes_the_same_number_of_queries(
    owner, product, lockers, django_assert_max_num_queries
):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    def count():
        with CaptureQueriesContext(
            connection,
        ) as found:
            owner.get(reverse(LIST))
        return len(found)

    count()
    first = count()
    for n in range(2, 12):
        made = Product.objects.create(sku=f"QN-{n}", name="A", slug=f"a-{n}", category=lockers)
        ProductVariant.objects.create(product=made, sku=f"QN-{n}-STD", price=5)
    assert count() == first


def test_several_at_once(owner, product, lockers):
    other = Product.objects.create(sku="QN-2", name="B", slug="b", category=lockers)

    def run(name):
        data = {"action": name, "_selected_action": [product.pk, other.pk]}
        response = owner.post(reverse(LIST), data, follow=True)
        product.refresh_from_db(), other.refresh_from_db()
        return said(response)

    text = run("publish_selected")
    assert "B (QN-2) was left as it was" in text and "Done: 1 on the website" in text
    assert product.is_active and not other.is_active
    run("hide_selected")
    assert not product.is_active
    run("archive_selected")
    assert product.archived_at and other.archived_at
    assert listed(owner) == set()


def test_deleting_is_not_offered_for_several_at_once(owner, product):
    for name in ("product", "category", "material", "colour"):
        response = owner.get(reverse(f"admin:catalog_{name}_changelist"))
        form = response.context["action_form"]
        assert form is None or "delete_selected" not in dict(form.fields["action"].choices)


# ---------- Who may do what ----------


def test_staff_who_may_only_look(client, product):
    user = User.objects.create_user("staff@example.com", "a-Long-test-passw0rd", is_staff=True)
    names = ["product", "productvariant", "productimage", "productdimension"]
    user.user_permissions.set(
        Permission.objects.filter(codename__in=[f"view_{name}" for name in names])
    )
    client.force_login(user)
    response = client.get(url(product))
    assert response.status_code == 200 and "originals" not in response.content.decode()
    assert response.context["actions_submit_line"] == []
    assert client.post(url(product), {PUBLISH: "1"}).status_code == 403
    client.post(reverse(LIST), {"action": "publish_selected", "_selected_action": [product.pk]})
    product.refresh_from_db()
    assert not product.is_active


# ---------- Categories, materials and colours ----------


def test_categories(owner, product):
    steel = Category.objects.get(path="steel")
    response = owner.post(
        reverse("admin:catalog_category_add"),
        {"parent": steel.pk, "name": "Shoe racks", "slug": "shoe-racks", "is_active": "on",
         "sort_order": "0", "menu_order": "0"},
        follow=True,
    )  # fmt: skip
    assert response.status_code == 200 and Category.objects.filter(path="steel/shoe-racks").exists()
    page = owner.get(reverse("admin:catalog_category_change", args=[steel.pk]))
    assert "/shop/steel/" in page.content.decode()
    page = owner.get(reverse("admin:catalog_category_change", args=[product.category_id]))
    parents = page.context["adminform"].form.fields["parent"].queryset
    assert all(category.parent_id is None for category in parents)
    delete = reverse("admin:catalog_category_delete", args=[steel.pk])
    assert owner.get(delete).status_code == 403  # the menu and the footer link to it
    used = reverse("admin:catalog_category_delete", args=[product.category_id])
    owner.post(used, {"post": "yes"})
    assert Category.objects.filter(pk=product.category_id).exists()  # a product is in it


def test_materials_and_colours(owner):
    for name, data in (
        ("material", {"name": "Steel", "slug": "steel"}),
        ("colour", {"name": "Navy", "slug": "navy", "hex": "#26364f"}),
    ):
        owner.post(reverse(f"admin:catalog_{name}_add"), data)
        assert owner.get(reverse(f"admin:catalog_{name}_changelist")).status_code == 200
    assert Material.objects.get().name == "Steel" and Colour.objects.get().hex == "#26364f"
