"""S2 milestone 4: the product spreadsheet (docs/S2_PLAN.md section 4)."""

import io
import re
from decimal import Decimal
from pathlib import Path
from unittest import mock

import pytest
from django.apps import apps
from django.conf import settings as project
from django.core.management import CommandError, call_command
from openpyxl import Workbook, load_workbook
from PIL import Image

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
from catalog.sample import sample_skus
from catalog.spreadsheet import check, workbook
from catalog.spreadsheet.columns import BY_KEY, COLUMNS, EXAMPLE_SECOND, categories, lists
from catalog.spreadsheet.save import save
from core.storage import PrivateFileSystemStorage

pytestmark = pytest.mark.django_db
TEMPLATE = Path(project.BASE_DIR) / "docs" / "QNC_product_template.xlsx"
SOFA = "Sofas > 3 seater sofas"


@pytest.fixture(autouse=True)
def folders(tmp_path, settings, monkeypatch):
    settings.MEDIA_ROOT = tmp_path / "public"
    private = PrivateFileSystemStorage(location=tmp_path / "private")
    monkeypatch.setattr(ProductImage._meta.get_field("original"), "storage", private)
    monkeypatch.setattr(product_pictures, "start", lambda pk: None)  # milestone 2's own tests
    (tmp_path / "pics").mkdir()
    return tmp_path


def row(sku="QN-1-STD", code="QN-1", **values):
    """A new product's row, with everything it needs."""
    base = {"name": "Grey sofa", "category": SOFA, "price": 1000, "stock": 2}
    return {"code": code, "sku": sku, **base, **values}


def sheet_file(folder, rows, keys=None, name="products.xlsx"):
    """A workbook with these rows, as somebody typing into Excel would save it."""
    book = Workbook()
    sheet = book.active
    sheet.title = "Products"
    keys = keys or [column.key for column in COLUMNS]
    sheet.append([BY_KEY[key].heading for key in keys])
    for values in rows:
        sheet.append([values.get(key) for key in keys])
    book.save(folder / name)
    return folder / name


@pytest.fixture
def run(folders):
    def run(*rows, pictures=False, stock=False, keys=None):
        path = sheet_file(folders, rows, keys)
        return check.run(path, folders / "pics" if pictures else None, stock)

    return run


@pytest.fixture
def load(run):
    def load(*rows, **options):
        plan = run(*rows, **options)
        assert plan.errors == []
        save(plan)
        return plan

    return load


def one_error(plan, *parts):
    assert len(plan.errors) == 1, plan.errors
    for part in parts:
        assert part in plan.errors[0], plan.errors[0]


def letter(key):
    return workbook.get_column_letter([c.key for c in COLUMNS].index(key) + 1)


def add_picture(folder, name, side=1200, colour="red"):
    Image.new("RGB", (side, side), colour).save(folder / "pics" / name)


# ---------- The template ----------


def cells(path):
    book = load_workbook(path)
    return {
        sheet.title: (
            [[cell.value for cell in line] for line in sheet.iter_rows()],
            [
                (str(r.sqref), r.formula1, r.showErrorMessage, r.errorStyle)
                for r in sheet.data_validations.dataValidation
            ],
            {k: (v.width, v.number_format) for k, v in sheet.column_dimensions.items()},
        )
        for sheet in book
    }


def test_the_template_in_docs_is_the_one_the_command_writes(tmp_path):
    """After changing the columns or lists, run:
    manage.py product_template docs/QNC_product_template.xlsx --overwrite"""
    call_command("product_template", str(tmp_path / "new.xlsx"), stdout=io.StringIO())
    assert cells(tmp_path / "new.xlsx") == cells(TEMPLATE)


def test_the_template_has_three_sheets_and_no_products():
    book = load_workbook(TEMPLATE)
    assert book.sheetnames == ["Products", "How to fill in", "Lists"]
    sheet = book["Products"]
    assert sheet.max_row == 1 and sheet.freeze_panes == "C2"
    assert [cell.value.removesuffix(" *") for cell in sheet[1]] == [c.heading for c in COLUMNS]
    assert [c.value for c in sheet[1] if c.value.endswith("*")] == [
        "Product code *", "Name *", "Category *", "Version code (SKU) *",
        "Price (₹, GST included) *",
    ]  # fmt: skip
    plan = check.run(TEMPLATE)
    assert plan.errors == ["The Products sheet has no rows."]


def test_every_dropdown_points_at_its_whole_list():
    book = load_workbook(TEMPLATE)
    source = book["Lists"]
    names = {cell.value: cell.column for cell in source[1]}
    rules = {
        str(r.sqref).split("2:")[0]: r for r in book["Products"].data_validations.dataValidation
    }
    wanted = {letter(c.key): c for c in COLUMNS if c.choices}
    assert set(rules) == set(wanted)
    for column_letter, column in wanted.items():
        number = names[column.choices]
        values = [
            c.value for c in source[workbook.get_column_letter(number)][1:] if c.value is not None
        ]
        assert values == lists()[column.choices]
        first, last = rules[column_letter].formula1.replace("Lists!", "").split(":")
        name = workbook.get_column_letter(number)
        assert (first, last) == (f"${name}$2", f"${name}${len(values) + 1}")


def test_codes_stay_text_in_the_template():
    sheet = load_workbook(TEMPLATE)["Products"]
    assert sheet.column_dimensions[letter("hsn_code")].number_format == "@"
    assert sheet.column_dimensions[letter("price")].number_format == workbook.RUPEES


def test_the_guide_explains_every_column_and_has_one_filled_example(load, run):
    sheet = load_workbook(TEMPLATE)["How to fill in"]
    texts = {cell.value for line in sheet.iter_rows() for cell in line}
    assert all(column.help in texts for column in COLUMNS)
    lines = [" ".join(str(c.value) for c in line if c.value) for line in sheet.iter_rows()]
    for term in ("SKU", "GST", "HSN", "SAC", "MRP"):  # explained where it first appears
        first = next(line for line in lines if term in line)
        assert first.startswith(("SKU", "GST", "HSN and SAC", "MRP")), first
    for column in COLUMNS:
        if column.kind in ("cm", "sizes", "money", "rate", "whole"):
            assert re.search(r"\((cm|₹, GST included|%|days|pieces or sets)\)$", column.heading)
    found = [line for line in sheet.iter_rows(values_only=True) if line[0] == "EXAMPLE-01"]
    assert len(found) == 2 and len(found[0]) == len(COLUMNS)

    # Copied as it is, it is refused. With real codes, the same rows import.
    rows = [dict(zip(BY_KEY, line, strict=True)) for line in found]
    plan = run(*rows)
    assert len(plan.errors) == 2 and "This is the example" in plan.errors[0]
    for values in rows:
        values["code"] = "QN-1"
        values["sku"] = values["sku"].replace("EXAMPLE-01", "QN-1")
        values.pop("pictures"), values.pop("alt_text")
    load(*rows)
    product = Product.objects.get()
    assert product.width_mm == 2100 and product.key_features.count("\n") == 1
    assert [(d.label, d.value_mm) for d in product.dimensions.all()] == [
        ("Seat height", 440), ("Seat depth", 560),
    ]  # fmt: skip
    large, small = product.variants.all()
    assert (large.is_default, large.stock_qty, large.track_stock) == (True, 4, True)
    assert (small.is_default, small.width_mm, small.track_stock) == (False, 1600, False)
    assert small.price == EXAMPLE_SECOND["price"]


def test_files_are_never_replaced_by_accident(tmp_path):
    path = tmp_path / "a.xlsx"
    path.write_bytes(b"something of mine")
    for command in ("product_template", "export_products"):
        with pytest.raises(CommandError, match="already there"):
            call_command(command, str(path))
        with pytest.raises(CommandError, match="must end in .xlsx"):
            call_command(command, str(tmp_path / "a.csv"))
    assert path.read_bytes() == b"something of mine"


# ---------- A first import ----------


def test_new_products_are_saved_hidden_with_their_variants(load):
    plan = load(
        row(sku="QN-1-A", size_label="Small", option_label="Size", hsn_code=9401, code_type="HSN",
            gst_rate=18, material="fabric", colour="navy", also_in="Sofas > Fabric sofas",
            country_of_origin="India", family="Milan Sofa"),
        {"code": "QN-1", "sku": "QN-1-B", "price": "1,23,456.50", "size_label": "Large",
         "made_to_order": "yes", "lead_time_days": 21, "default": "Yes", "active": "No",
         "mrp": 200000},
    )  # fmt: skip
    product = Product.objects.get()
    assert not product.is_active and product.slug == "grey-sofa"
    assert product.category.parent.slug == "sofas" and product.category.menu_group == "By size"
    assert [c.name for c in product.also_in.all()] == ["Fabric sofas"]
    assert (product.hsn_code, product.code_type, product.gst_rate) == ("9401", "hsn", 18)
    assert (product.material.name, product.colour.name, product.colour.hex) == (
        "Fabric", "Navy", "#26364F",
    )  # fmt: skip
    assert product.family == "milan-sofa" and product.unit == "nos"
    small, large = product.variants.all()
    assert (small.sku, small.price, small.stock_qty, small.is_default) == ("QN-1-A", 1000, 2, False)
    assert large.price == Decimal("123456.50") and large.is_default and not large.is_active
    assert (large.track_stock, large.lead_time_days, large.stock_qty) == (False, 21, 0)
    assert not PriceHistory.objects.exists()  # hidden products have no history yet
    assert "New product QN-1: Grey sofa" in plan.changes
    assert "New category Sofas > Fabric sofas" in plan.changes
    assert plan.count() == "1 products (1 new) and 2 variants (2 new)."


def test_checking_saves_nothing(run):
    plan = run(row(material="Cane", colour="Navy"))
    assert plan.errors == [] and plan.changes
    for model in (Product, ProductVariant, Material, Colour):
        assert not model.objects.exists()
    assert Category.objects.filter(parent=None).count() == Category.objects.count()
    assert any('"Cane" is a new material' in text for text in plan.warnings)


def test_products_share_new_categories_materials_and_colours(load):
    load(
        row(material="Cane", colour="Sky", colour_square="#88bbee"),
        row("QN-2-STD", "QN-2", material="CANE", colour="sky", name="Grey sofa"),
    )
    assert Material.objects.get().name == "Cane" and Colour.objects.get().hex == "#88BBEE"
    first, second = Product.objects.order_by("sku")
    assert first.category == second.category and first.material == second.material
    assert (first.slug, second.slug) == ("grey-sofa", "grey-sofa-qn-2")


def test_a_category_in_the_database_wins_over_the_preview_menu(load):
    sofas = Category.objects.get(path="sofas")
    preview = categories()[SOFA]
    Category.objects.create(parent=sofas, name="Three seaters", slug=preview.slug)
    assert SOFA not in categories() and "Sofas > Three seaters" in categories()
    load(row(category="sofas>three seaters"))
    assert Product.objects.get().category.name == "Three seaters"


# ---------- Blank, CLEAR and repeated columns ----------


def test_importing_again_changes_nothing(load, run):
    rows = [row(finish="Matt", other_sizes="Seat height: 44.5", colour="Navy", mrp=1200)]
    load(*rows)
    before = Product.objects.values().get(), ProductVariant.objects.values().get()
    plan = load(*rows)
    assert plan.changes == [] and Product.objects.count() == 1
    assert before == (Product.objects.values().get(), ProductVariant.objects.values().get())


def test_a_blank_cell_keeps_the_value_and_clear_empties_it(load):
    load(row(finish="Matt", warranty="1 year", width=90, other_sizes="Seat height: 44",
             also_in="Sofas > Fabric sofas", material="Steel", colour="Navy", mrp=1200,
             size_label="One", lead_time_days=5))  # fmt: skip
    plan = load({"code": "QN-1", "sku": "QN-1-STD"})
    assert plan.changes == []

    clear = ("finish", "width", "other_sizes", "also_in", "material", "colour", "mrp",
             "size_label", "lead_time_days")  # fmt: skip
    plan = load({"code": "QN-1", "sku": "QN-1-STD", **dict.fromkeys(clear, "CLEAR")})
    assert len(plan.changes) == len(clear)
    product, variant = Product.objects.get(), ProductVariant.objects.get()
    assert (product.finish, product.width_mm, product.material, product.colour) == (
        "",
        None,
        None,
        None,
    )
    assert not product.also_in.exists() and not product.dimensions.exists()
    assert (variant.mrp, variant.size_label, variant.lead_time_days) == (None, "", None)
    assert product.warranty == "1 year" and variant.price == 1000


@pytest.mark.parametrize("key", [c.key for c in COLUMNS if not c.clears])
def test_clear_is_refused_where_a_value_is_needed(run, key):
    plan = run(row(**{key: "CLEAR"}))
    assert any(f"({BY_KEY[key].heading}): CLEAR can't be used here." in e for e in plan.errors)
    assert len(plan.errors) == 1


def test_clear_in_small_letters_is_an_ordinary_word(load):
    load(row(finish="Clear"))
    assert Product.objects.get().finish == "Clear"


def test_product_columns_may_be_on_any_row_but_must_agree(load, run):
    load(row(sku="QN-1-A", size_label="A"), row(sku="QN-1-B", size_label="B", finish="Matt"))
    assert Product.objects.get().finish == "Matt"
    plan = run(
        row(sku="QN-1-A", finish="Matt"), row(sku="QN-1-B"), row(sku="QN-1-C", finish="Gloss")
    )
    one_error(plan, f"Row 4, column {letter('finish')} (Finish)", "differs from row 2")


# ---------- Updating ----------


def test_changes_are_listed_and_only_they_are_saved(load):
    load(row(finish="Matt"))
    Product.objects.get().save()
    product = Product.objects.get()
    product.is_active = True
    product.save()
    plan = load(row(name="Blue sofa", price=1100.5, active="No"))
    assert plan.changes == [
        'QN-1, Name: "Grey sofa" to "Blue sofa"',
        "QN-1-STD, Price (₹, GST included): ₹1,000 to ₹1,100.50",
        "QN-1-STD, For sale: Yes to No",
    ]
    product = Product.objects.get()
    assert (product.name, product.slug, product.is_active) == ("Blue sofa", "grey-sofa", True)


def test_a_price_change_is_in_the_price_history(load):
    load(row())
    product = Product.objects.get()
    product.is_active = True
    product.save()
    load(row(price=900))
    assert list(PriceHistory.objects.values_list("price", flat=True)) == [1000, 900]


def test_stock_is_only_for_new_variants_unless_asked(load, run):
    load(row(stock=5))
    plan = load(row(stock=50, price=1001))
    assert ProductVariant.objects.get().stock_qty == 5
    assert any("stock of 1 variants differs" in text for text in plan.warnings)
    plan = load(row(stock=50, price=1001), stock=True)
    assert ProductVariant.objects.get().stock_qty == 50
    assert plan.changes == ["QN-1-STD, Stock (pieces or sets): 5 to 50"]


def test_stock_sold_during_an_import_is_kept(run):
    save(run(row(stock=5)))
    plan = run(row(stock=5, price=1100))
    ProductVariant.objects.filter(sku="QN-1-STD").update(stock_qty=4)  # an order
    save(plan)
    variant = ProductVariant.objects.get()
    assert (variant.price, variant.stock_qty) == (1100, 4)


def test_products_and_variants_left_out_stay_as_they_are(load):
    load(
        row(sku="QN-1-A", size_label="A"), row(sku="QN-1-B", size_label="B"), row("QN-2-A", "QN-2")
    )
    load(row(sku="QN-1-C", size_label="C"))
    assert list(ProductVariant.objects.order_by("sku").values_list("sku", "sort_order")) == [
        ("QN-1-A", 0), ("QN-1-B", 1), ("QN-1-C", 2), ("QN-2-A", 0),
    ]  # fmt: skip


def test_the_version_shown_first(load, run):
    two = [row(sku="QN-1-A", size_label="A"), row(sku="QN-1-B", size_label="B")]
    load(*two)
    first = ProductVariant.objects.get(is_default=True)
    assert first.sku == "QN-1-A"
    one_error(run({**two[0], "default": "No"}, two[1]), "Row 2", "must be shown first")
    one_error(
        run({**two[0], "default": "Yes"}, {**two[1], "default": "Yes"}), "Row 3", "Row 2 is already"
    )
    plan = load(two[0], {**two[1], "default": "Yes"})
    assert ProductVariant.objects.get(is_default=True).sku == "QN-1-B"
    assert plan.changes == ["QN-1-B is shown first, in place of QN-1-A"]


# ---------- Mistakes, each with its row and column ----------

MISTAKES = [
    ("code", "qn-1", "Use capital letters"),
    ("code", "PH-1", "can't start with PH-"),
    ("code", "SAMPLE-1", "can't start with SAMPLE-"),
    ("sku", "QN 1", "Use capital letters"),
    ("sku", "QN-1", "QN-1 is a product code"),
    ("name", "x" * 201, "at most 200"),
    ("name", None, "A new product needs this"),
    ("category", None, "A new product needs this"),
    ("category", "Sofas", "not in the list of categories"),
    ("category", "Sofas > Thrones", "not in the list of categories"),
    ("also_in", "Sofas > Fabric sofas; Beds", '"Beds" is not in the list'),
    ("short_description", "x" * 251, "at most 250"),
    ("colour", "Mist", '"Mist" is not in the list'),
    ("colour_square", "blue", "six digits"),
    ("colour_square", "#112233", "Fill in the colour's name"),
    ("width", "two metres", "is not a number"),
    ("width", 0, "can't be right"),
    ("width", 45.55, "one decimal place"),
    ("width", -5, "can't be below 0"),
    ("other_sizes", "44", "needs a name, a colon"),
    ("other_sizes", "Seat: 44; seat: 45", "is there twice"),
    ("gst_rate", 0.18, "Type 18"),
    ("gst_rate", "0.05%", "Type 5"),
    ("gst_rate", 118, "must not be more than 100"),
    ("unit", "pieces", "Choose from the list"),
    ("family", "സോഫ", "Use English letters"),
    ("price", None, "A new row needs a price"),
    ("price", 0, "more than 0"),
    ("price", -1, "can't be below 0"),
    ("price", 10.999, "decimal places"),
    ("price", "12,50", "is not a number"),
    ("price", "ask", "is not a number"),
    ("price", True, "must be a number"),
    ("mrp", 999, "is above the MRP"),
    ("stock", 1.5, "whole number"),
    ("stock", -1, "can't be below 0"),
    ("made_to_order", "maybe", "Choose Yes or No"),
    ("active", 1, "Choose Yes or No"),
    ("lead_time_days", 99999, "less than or equal to"),
    ("size_label", "x" * 51, "at most 50"),
    ("price", "=10*100", "This is a formula"),
    ("name", "=A1", "This is a formula"),
]


@pytest.mark.parametrize(("key", "value", "message"), MISTAKES)
def test_each_mistake_is_reported_once_at_its_cell(run, key, value, message):
    plan = run(row("QN-9-STD", "QN-9"), row(**{key: value}))
    one_error(plan, f"Row 3, column {letter(key)} ({BY_KEY[key].heading}): ", message)


@pytest.mark.parametrize(
    ("values", "key", "message"),
    [
        ({"hsn_code": "940", "code_type": "HSN"}, "hsn_code", "4, 6 or 8 digits"),
        ({"hsn_code": "9401"}, "hsn_code", "its type together"),
        ({"code_type": "GST"}, "code_type", "Choose HSN or SAC"),
        ({"hsn_code": "9401", "code_type": "GST"}, "code_type", "Choose HSN or SAC"),
    ],
)
def test_tax_codes(run, values, key, message):
    one_error(run(row(**values)), f"column {letter(key)}", message)


def test_dates_made_by_excel_are_refused(run):
    import datetime

    plan = run(row(size_text=datetime.date(2027, 3, 2)))
    one_error(plan, "Row 2", "turned this into a date")


def test_all_the_mistakes_are_reported_together_in_order(run):
    plan = run(row(price=0, width="x"), row("QN-2-STD", "QN-2", gst_rate=0.18))
    assert [error.split(",")[0] for error in plan.errors] == ["Row 2", "Row 2", "Row 3"]


def test_repeated_codes_and_skus(load, run):
    one_error(run(row(), row()), "Row 3", "QN-1-STD is also on row 2")
    load(row(), row("QN-2-STD", "QN-2"))
    one_error(run(row("QN-2-STD")), "QN-2-STD belongs to the product QN-2")
    one_error(run(row("QN-3-STD", "QN-1-STD")), "column A", "already used")
    one_error(run(row("QN-2", "QN-3")), "(SKU)", "already used")


def test_codes_of_the_sample_products_are_refused(run):
    assert {"SOF-0001", "STL-0017"} & sample_skus() and "DELIVERY" not in sample_skus()
    code = next(sku for sku in sorted(sample_skus()) if sku.count("-") == 1)
    one_error(run(row("QN-1-STD", code)), "column A", "sample product")


def test_a_price_above_the_saved_mrp(load, run):
    load(row(mrp=1200))
    one_error(run({"code": "QN-1", "sku": "QN-1-STD", "price": 1300}), "(Price (", "above the MRP")


def test_a_colour_has_one_square(load, run):
    load(row(colour="Navy"))
    assert run(row(colour="Navy", colour_square="#26364f")).errors == []
    one_error(run(row(colour="Navy", colour_square="#000000")), "Navy is already #26364F")


def test_warnings(run):
    texts = " ".join(
        run(
            row(sku="QN-1-A", unit="rft", gst_rate=12, stock=None), row(sku="QN-1-B", stock=None)
        ).warnings
    )
    for part in (
        "for the 3D planner", "12% is not a usual rate", "Out of stock", "can't tell all",
        "Before QN-1 can be shown it needs a tax code and a picture",
    ):  # fmt: skip
        assert part in texts, part


def test_a_price_that_falls_by_half_is_questioned(load, run):
    load(row())
    assert "falls from ₹1,000 to ₹100." in " ".join(run(row(price=100)).warnings)


def test_planner_codes_are_reported(run, monkeypatch):
    items = mock.Mock()
    items.objects.filter.return_value.exclude.return_value.values_list.return_value = ["QN-1-STD"]
    monkeypatch.setattr(apps, "is_installed", lambda name: True)
    monkeypatch.setattr(apps, "get_model", lambda *names: items)
    assert "QN-1-STD is also the code of a 3D planner item" in " ".join(run(row()).warnings)
    assert items.objects.filter.call_args.kwargs == {"sku__in": ["QN-1", "QN-1-STD"]}


def test_an_archived_product_is_mentioned(load, run):
    load(row())
    publishing.archive(Product.objects.get())
    assert "is in the archive" in " ".join(run(row()).warnings)


# ---------- A suggested category ----------


def test_a_suggested_category_waits_until_staff_add_it(folders, run, load):
    waits = row(category=None, suggested_category="Steel furniture > Shoe racks")
    plan = run(row("QN-2-STD", "QN-2"), waits)
    assert plan.errors == [] and plan.waiting == [3]
    found = [text for text in plan.warnings if "only suggested" in text]
    assert len(found) == 1 and found[0].startswith(
        f"Row 3, column {letter('suggested_category')} (Suggested category): "
    )
    path = str(sheet_file(folders, [waits]))
    call_command("check_products", path, stdout=io.StringIO())  # no error
    with pytest.raises(CommandError, match="only a suggested category: 2.*Nothing was saved"):
        call_command("import_products", path, stdout=io.StringIO())
    with pytest.raises(ValueError, match="suggested category"):
        save(run(waits))
    assert not Product.objects.exists()

    steel = Category.objects.get(path="steel")
    racks = Category.objects.create(parent=steel, name="Shoe racks", slug="shoe-racks")
    plan = run(waits)
    assert plan.waiting == [] and not any("suggest" in text for text in plan.warnings)
    load(waits)
    assert Product.objects.get().category == racks
    assert load(waits).changes == []


def test_a_suggestion_is_not_used_when_there_is_a_category(load, run):
    plan = load(row(suggested_category="Thrones"))
    assert Product.objects.get().category.name == "3 seater sofas"
    assert any('"Thrones" is suggested' in text for text in plan.warnings)
    plan = run(row(category=None, suggested_category="Thrones"))
    assert plan.waiting == [] and plan.errors == []  # the product has a category already


def test_a_suggestion_that_fits_two_categories_waits(run):
    plan = run(row(category=None, suggested_category="Bunk beds"))
    assert plan.waiting == [2] and "More than one category" in " ".join(plan.warnings)


def test_a_wrong_category_is_an_error_even_with_a_suggestion(run):
    one_error(run(row(category="Thrones", suggested_category="Thrones")), "not in the list")


# ---------- The file itself ----------


def test_files_that_cannot_be_read(folders):
    assert "no file" in check.run(folders / "none.xlsx").errors[0]
    for name in ("a.xls", "a.xlsx", "a.csv"):
        (folders / name).write_bytes(b"\xd0\xcf\x11\xe0 an old or protected file")
        assert "Save it as .xlsx" in check.run(folders / name).errors[0]
    book = Workbook()
    book.save(folders / "b.xlsx")
    assert check.run(folders / "b.xlsx").errors == ['There is no sheet called "Products".']


def test_headings(folders, run):
    path = folders / "h.xlsx"
    book = Workbook()
    book.active.title = "Products"
    book.active.append(
        ["product code *", "Prise", "MRP (₹, GST included)", "mrp (₹, gst included)"]
    )
    book.active.append(["QN-1", 1, 1, 1])
    book.save(path)
    errors = check.run(path).errors
    assert 'Column B: "Prise" is not one of the headings' in errors[0]
    assert 'Column D: "MRP (₹, GST included)" is there twice.' == errors[1]
    assert errors[2:] == ['The column "Version code (SKU)" is missing from row 1.']


def test_columns_may_move_or_be_left_out(load):
    load(row())
    load(row(price=1500), keys=["price", "sku", "code"])
    assert ProductVariant.objects.get().price == 1500


def test_row_numbers_count_blank_rows_and_formatting_is_ignored(run):
    plan = run(row(), {}, {}, row("QN-2-STD", "QN-2", price=0))
    one_error(plan, "Row 5")


def test_too_many_rows(run, monkeypatch):
    monkeypatch.setattr(workbook, "MAX_ROWS", 2)
    plan = run(*(row(f"QN-1-{n}", size_label=str(n)) for n in range(3)))
    one_error(plan, "more than 2 rows")


# ---------- All or nothing ----------


def test_one_mistake_stops_the_whole_import(folders):
    path = sheet_file(folders, [row(), row("QN-2-STD", "QN-2", price=0)])
    out = io.StringIO()
    with pytest.raises(CommandError, match="1 errors. Nothing was saved."):
        call_command("import_products", str(path), stdout=out)
    assert "Row 3" in out.getvalue() and not Product.objects.exists()
    with pytest.raises(ValueError, match="never imported"):
        save(check.run(path))


def test_a_failure_while_saving_leaves_nothing_behind(folders, run, monkeypatch):
    add_picture(folders, "QN-1_1.jpg")
    add_picture(folders, "QN-2_1.jpg")
    plan = run(row(material="Cane"), row("QN-2-STD", "QN-2"), pictures=True)
    real, calls = ProductImage.save, []

    def fail_on_the_second(image, *args, **kwargs):
        calls.append(image)
        real(image, *args, **kwargs)
        if len(calls) == 2:
            raise ConnectionError("the database went away")

    monkeypatch.setattr(ProductImage, "save", fail_on_the_second)
    with pytest.raises(ConnectionError):
        save(plan)
    for model in (Product, ProductVariant, ProductImage, Material):
        assert not model.objects.exists(), model
    assert [p for p in (folders / "private").rglob("*") if p.is_file()] == []


# ---------- Pictures ----------


def names(product, **filters):
    images = product.images.filter(**filters)
    return [Path(i.original.name).stem for i in images]


def test_pictures_by_sku_in_the_file_name(folders, load):
    for number, colour in ((10, "red"), (2, "green"), (1, "blue")):
        add_picture(folders, f"QN-1_{number}.jpg", colour=colour)
    add_picture(folders, "qn-1-std_1.png", colour="white")
    plan = load(row(alt_text="Front; ; Back"), pictures=True)
    product = Product.objects.get()
    assert names(product) == ["QN-1_1", "QN-1_2", "QN-1_10", "qn-1-std_1"]
    assert names(product, variant__sku="QN-1-STD") == ["qn-1-std_1"]
    assert list(product.images.values_list("alt_text", flat=True)) == ["Front", "", "Back", ""]
    assert "QN-1, Pictures: 3 new" in plan.changes
    assert "1200 pixels" in " ".join(plan.warnings)
    assert load(row(alt_text="Front; ; Back"), pictures=True).changes == []


def test_pictures_in_the_column(folders, load, run):
    add_picture(folders, "Front view.jpg")
    add_picture(folders, "side.jpg", colour="green")
    add_picture(folders, "QN-1_1.jpg", colour="blue")  # the column wins
    plan = load(row(pictures="side.JPG; Front view.jpg"), pictures=True)
    product = Product.objects.get()
    first = list(product.images.all())
    assert names(product) == ["side", "Front_view"]
    assert any("QN-1_1.jpg is not used" in text for text in plan.warnings)

    # A new order and one less, and the photo that stays is not copied again.
    plan = load(row(pictures="Front view.jpg"), pictures=True)
    assert plan.changes == ["QN-1, Pictures: 1 removed"]
    assert list(product.images.all()) == [first[1]]
    assert len([p for p in (folders / "private").rglob("*") if p.is_file()]) >= 1
    plan = load(row(pictures="CLEAR"))
    assert not product.images.exists() and plan.changes == ["QN-1, Pictures: 1 removed"]


def test_problems_with_pictures(folders, run):
    add_picture(folders, "small.jpg", side=1000)
    Image.new("RGB", (1300, 1200)).save(folders / "pics" / "wide.jpg")
    (folders / "pics" / "phone.heic").write_bytes(b"\0\0\0\x18ftypheic" + b"\0" * 99)
    (folders / "pics" / "Thumbs.db").write_bytes(b"x")
    (folders / "pics" / "more").mkdir()
    plan = run(row(pictures="small.jpg; wide.jpg; phone.heic; none.jpg"), pictures=True)
    assert all(e.startswith(f"Row 2, column {letter('pictures')}") for e in plan.errors)
    for error, part in zip(
        plan.errors, ("small.jpg: The picture is 1000", "square", "HEIC", "no file none.jpg"),
        strict=True,
    ):  # fmt: skip
        assert part in error
    assert any("folder more was not looked in" in text for text in plan.warnings)
    add_picture(folders, "a.jpg")
    one_error(run(row(pictures="a.jpg; A.jpg"), pictures=True), "is there twice")
    one_error(run(row(alt_text="Front"), pictures=True), "1 texts and 0 pictures")
    assert "no folder" in check.run(sheet_file(folders, [row()]), folders / "x").errors[0]


def test_without_the_folder_pictures_are_left_alone(load):
    plan = load(row(pictures="front.jpg", alt_text="The front"))
    assert any("Give the folder with --pictures" in text for text in plan.warnings)
    assert not ProductImage.objects.exists()


# ---------- Export ----------


def test_an_export_can_be_imported_without_changes(folders, load):
    add_picture(folders, "QN-1_1.jpg")
    load(
        row(sku="QN-1-A", size_label="1", description="Line one\nLine two", hsn_code="0401",
            code_type="HSN", gst_rate=18, width=45.5, other_sizes="Seat height: 44.5; Arm: 60",
            colour="Navy", material="Cane", also_in="Sofas > Fabric sofas; Sofas > Recliners",
            alt_text="The front", mrp=1500.5, option_label="Size", key_features="A\nB"),
        row(sku="QN-1-B", size_label="2", made_to_order="Yes", lead_time_days=9, default="Yes",
            variant_width=50, active="No"),
        row("QN-2-STD", "QN-2", name="@SUM(A1)", unit="rft", importer="A Ltd,\nMumbai"),
        pictures=True,
    )  # fmt: skip
    formula = ProductVariant.objects.get(sku="QN-1-A")
    formula.size_label = "=1+1"  # typed in the admin, where it is ordinary text
    formula.save()
    path = folders / "out.xlsx"
    out = io.StringIO()
    call_command("export_products", str(path), stdout=out)
    assert "(3 variants)" in out.getvalue()
    sheet = load_workbook(path)["Products"]
    assert sheet[f"{letter('size_label')}2"].data_type == "s"  # text, never a formula
    assert sheet[f"{letter('hsn_code')}2"].value == "0401"
    plan = check.run(path)
    assert (plan.errors, plan.changes) == ([], [])


def test_a_product_without_variants_is_named_in_the_export(load, folders):
    load(row())
    ProductVariant.objects.get().delete()
    out = io.StringIO()
    call_command("export_products", str(folders / "o.xlsx"), stdout=out)
    assert "no variant: QN-1" in out.getvalue()


# ---------- The commands ----------


def test_the_commands_say_what_they_did(folders):
    add_picture(folders, "QN-1_1.jpg", side=2000)
    path = str(sheet_file(folders, [row()]))
    pictures = ["--pictures", str(folders / "pics")]
    call_command("check_products", path, *pictures, stdout=(out := io.StringIO()))
    assert "New product QN-1" in out.getvalue() and "Nothing was saved" in out.getvalue()
    assert not Product.objects.exists()
    call_command("import_products", path, *pictures, stdout=(out := io.StringIO()))
    assert "Saved: 1 products (1 new)" in out.getvalue()
    assert "1 pictures are being prepared" in out.getvalue()
    call_command("import_products", path, *pictures, stdout=(out := io.StringIO()))
    assert "No changes." in out.getvalue()
    assert ProductImage.objects.count() == 1
