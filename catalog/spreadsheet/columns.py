"""The spreadsheet's columns, in order, and the values that its dropdowns offer."""

import re
import unicodedata
from dataclasses import dataclass

from django.conf import settings

from catalog.models import Category, Colour, Material
from core.nav_sample import TOP_LINKS, subcategory_slug
from core.tax import CodeType
from core.units import Unit

CLEAR = "CLEAR"
# The codes of the filled example on the guide sheet. An import refuses them.
EXAMPLE_PREFIX = "EXAMPLE-"


@dataclass(frozen=True)
class Column:
    key: str
    heading: str
    group: str
    kind: str  # How check.py reads the cell.
    help: str
    example: object = ""
    needed: str = ""  # One of the four texts below. Blank: optional.
    field: str = ""  # The model field, when it is one. Its value goes there as it is.
    choices: str = ""  # A list on the Lists sheet.
    strict: bool = False  # Excel refuses anything that is not in the list.
    width: int = 16
    clears: bool = True  # Whether CLEAR may empty it.

    @property
    def is_text(self) -> bool:
        """Excel must keep what is typed: a code such as 0401 keeps its zero."""
        return self.kind not in ("money", "whole", "rate", "cm")

    @property
    def required(self) -> bool:
        return self.needed in (ALWAYS, NEW_PRODUCT, NEW_VARIANT)


P, S, T, V, I = "Product", "Sizes", "Tax and legal", "Variant", "Pictures"  # noqa: E741
ALWAYS = "REQUIRED on every row"
NEW_PRODUCT = "REQUIRED for a new product"
NEW_VARIANT = "REQUIRED for a new row"
TO_SHOW = "Needed before the website can show the product"

COLUMNS = [
    Column(
        "code", "Product code", P, "code",
        "Your own short code for the product, the same on every row of that product. Use capital "
        "letters, numbers and hyphens (-) only. Choose it with care: it can't be changed later.",
        "EXAMPLE-01", ALWAYS, width=18, clears=False,
    ),
    Column(
        "name", "Name", P, "text", "The product's name, as customers will read it.",
        "Three seater fabric sofa, grey", NEW_PRODUCT, "name", width=34, clears=False,
    ),
    Column(
        "category", "Category", P, "category",
        "The part of the shop it belongs to. Click the cell and choose from the list. If nothing "
        'fits, leave this blank and fill in "Suggested category".',
        "Sofas > 3 seater sofas", NEW_PRODUCT, "category", "Category", True, 30, False,
    ),
    Column(
        "also_in", "Other categories", P, "categories",
        "Other categories that should show this product too. Copy them from the Lists sheet and "
        "put a semicolon (;) between them.",
        "Sofas > Fabric sofas", width=30,
    ),
    Column(
        "suggested_category", "Suggested category", P, "text",
        "Only when none of the listed categories fits: the name you would give it, such as Steel "
        "furniture > Shoe racks. We look at it with you and add it to the website. Until then the "
        "product waits.",
        "", width=30, clears=False,
    ),
    Column(
        "short_description", "Short description", P, "text",
        "One or two sentences, at most 250 letters and spaces.",
        "A comfortable three seater with washable cushion covers.", "", "short_description",
        width=34,
    ),
    Column(
        "description", "Description", P, "text",
        "The full description. To start a new line inside a cell, hold Alt and press Enter.",
        "A sofa for everyday use, with a solid wood frame.", "", "description", width=44,
    ),
    Column(
        "key_features", "Key features", P, "lines",
        "The best points of the product, one on each line.",
        "Solid wood frame\nWashable cushion covers", "", "key_features", width=34,
    ),
    Column(
        "in_the_box", "In the box", P, "lines", "What the customer receives. One on each line.",
        "1 sofa\n3 seat cushions", "", "in_the_box", width=28,
    ),
    Column(
        "care_instructions", "Care", P, "lines",
        "How to clean and look after it. One on each line.",
        "Vacuum once a week\nKeep out of direct sunlight", "", "care_instructions", width=28,
    ),
    Column(
        "material", "Material", P, "material",
        "The main material. Choose from the list, or type a new one.",
        "Fabric", "", "material", "Material",
    ),
    Column(
        "colour", "Colour", P, "colour",
        "The main colour. Choose from the list, or type a new one and fill in the next column.",
        "Grey", "", "colour", "Colour",
    ),
    Column(
        "colour_square", "Colour square", P, "hex",
        "Only for a colour that is not in the list. The website shows each colour as a small "
        "square, and this is the computer code of that colour: # and six letters or numbers, such "
        "as #26364F. If you don't know it, leave it blank and tell us the colour.",
        "", clears=False,
    ),
    Column(
        "finish", "Finish", P, "text",
        "How the surface looks or is treated, such as Matt or Powder-coated.",
        "Woven fabric", "", "finish",
    ),
    Column(
        "family", "Same item in other colours", P, "slug",
        "For one design that you sell as separate products in different colours: write the same "
        "word or words on each of them. The website then links them to each other.",
        "three-seater-fabric-sofa", "", "family", width=26,
    ),
    Column(
        "size_text", "Size on the card", P, "text",
        "A few words that show under the product's picture in the shop.",
        "3 seater", "", "size_text",
    ),
    Column(
        "width", "Width (cm)", S, "cm",
        "From side to side, in centimetres. The number only.", 210, "", "width_mm",
    ),
    Column(
        "depth", "Depth (cm)", S, "cm",
        "From front to back, in centimetres. The number only.", 90, "", "depth_mm",
    ),
    Column(
        "height", "Height (cm)", S, "cm",
        "From the floor to the top, in centimetres. The number only.", 85, "", "height_mm",
    ),
    Column(
        "other_sizes", "Other sizes (cm)", S, "sizes",
        "Any other size in centimetres: its name, a colon (:) and the number. Put a semicolon (;) "
        "between sizes.",
        "Seat height: 44; Seat depth: 56", width=32,
    ),
    Column(
        "hsn_code", "Tax code (HSN or SAC)", T, "code",
        "The government's number for this kind of goods or service, used for GST. Ask your "
        "accountant.",
        "9401", TO_SHOW, "hsn_code",
    ),
    Column(
        "code_type", "Tax code type", T, "code_type", "Choose HSN for goods, or SAC for services.",
        "HSN", TO_SHOW, "code_type", "Tax code type",
    ),
    Column(
        "gst_rate", "GST rate (%)", T, "rate",
        "The tax rate in percent, from your accountant. Type the number only: 18, not 18%.",
        18, TO_SHOW, "gst_rate", "GST rate (%)",
    ),
    Column(
        "unit", "Sold by", T, "unit",
        "How you count it. nos: single pieces. set: sets. rft: running feet. sqft: square feet. "
        "Products sold by rft or sqft are only for the website's 3D room planner, and do not show "
        "in the shop. Blank means nos.",
        "nos", "", "unit", "Sold by", True, clears=False,
    ),
    Column(
        "country_of_origin", "Country of origin", T, "text", "The country it was made in.",
        "India", "", "country_of_origin",
    ),
    Column(
        "importer", "Importer", T, "text",
        "Only for goods made outside India: the name and full address of the company that brought "
        "them in.",
        "", "", "importer", width=28,
    ),
    Column(
        "warranty", "Warranty", T, "text", 'What is covered and for how long, or "No warranty".',
        "No warranty", "", "warranty", width=28,
    ),
    Column(
        "returns_note", "Returns", T, "text",
        "Only if this product's returns are different from the shop's.", "", "", "returns_note",
        width=28,
    ),
    Column(
        "option_label", "What the customer chooses", V, "text",
        "Only if the product comes in more than one size or version: the word above the choices. "
        "The same on every row of the product.",
        "Seats", "", "option_label", width=26,
    ),
    Column(
        "sku", "Version code (SKU)", V, "code",
        "The code of this version. Every row has its own, different from the product code. For a "
        "product with one version, add -STD to the product code. It can't be changed later.",
        "EXAMPLE-01-3S", ALWAYS, width=20, clears=False,
    ),
    Column(
        "size_label", "This size or version", V, "text",
        "The words on the button that the customer presses to choose it. Blank for a product with "
        "one version.",
        "3 seater", "", "size_label", width=20,
    ),
    Column(
        "variant_width", "This version's width (cm)", V, "cm",
        "Only if it differs from the product's width.", "", "", "width_mm",
    ),
    Column(
        "variant_depth", "This version's depth (cm)", V, "cm",
        "Only if it differs from the product's depth.", "", "", "depth_mm",
    ),
    Column(
        "variant_height", "This version's height (cm)", V, "cm",
        "Only if it differs from the product's height.", "", "", "height_mm",
    ),
    Column(
        "price", "Price (₹, GST included)", V, "money",
        "What the customer pays, in rupees with GST included. Type the number only: 1234567 shows "
        "as ₹12,34,567.",
        24999, NEW_VARIANT, "price", clears=False,
    ),
    Column(
        "mrp", "MRP (₹, GST included)", V, "money",
        "The maximum retail price printed on the product, in rupees, if it has one. For your "
        "records only: the website does not show it as a discount.",
        27999, "", "mrp",
    ),
    Column(
        "stock", "Stock (pieces or sets)", V, "whole",
        "How many you have now. It is read only the first time we receive a row. After that, your "
        "staff change the stock on the website itself.",
        4, "", "stock_qty", clears=False,
    ),
    Column(
        "made_to_order", "Made to order", V, "yes_no",
        "Yes: customers can order it with no stock. Blank means No.",
        "No", "", "", "Yes or No", True, clears=False,
    ),
    Column(
        "lead_time_days", "Time to make (days)", V, "whole",
        "For made to order: how many days it takes. Customers will see it, so give the real "
        "number, or leave it blank.",
        "", "", "lead_time_days",
    ),
    Column(
        "default", "Shown first", V, "yes_no",
        "Choose Yes on the one version that customers should see first. If you leave them all "
        "blank, it is the first row.",
        "Yes", "", "", "Yes or No", True, clears=False,
    ),
    Column(
        "active", "For sale", V, "yes_no",
        "Choose No if customers should not see or buy this version. Blank means Yes. New products "
        "stay hidden until they have been checked.",
        "Yes", "", "is_active", "Yes or No", True, clears=False,
    ),
    Column(
        "pictures", "Pictures", I, "files",
        "The names of the picture files, in the order to show them, with a semicolon (;) between "
        "them. Or leave this blank and name the files by product code: EXAMPLE-01_1.jpg, "
        "EXAMPLE-01_2.jpg. Files named by version code, such as EXAMPLE-01-3S_1.jpg, belong to "
        "that version only.",
        "grey-sofa-front.jpg; grey-sofa-side.jpg", TO_SHOW, width=36,
    ),
    Column(
        "alt_text", "What the pictures show", I, "alts",
        "A few words for each picture, in the same order, with a semicolon (;) between them. They "
        "are read aloud to people who can't see the picture.",
        "Grey sofa from the front; Grey sofa from the side", width=36,
    ),
]  # fmt: skip

BY_KEY = {column.key: column for column in COLUMNS}
BY_HEADING = {column.heading.casefold(): column for column in COLUMNS}
VARIANT_KEYS = [
    "sku", "size_label", "variant_width", "variant_depth", "variant_height", "price", "mrp",
    "stock", "made_to_order", "lead_time_days", "default", "active",
]  # fmt: skip
# One value for the whole product, on any of its rows.
PRODUCT_KEYS = [c.key for c in COLUMNS if c.key != "code" and c.key not in VARIANT_KEYS]

# A second example row: another version of the same product. The rest is blank: the same as above.
EXAMPLE_SECOND = {
    "code": "EXAMPLE-01",
    "sku": "EXAMPLE-01-2S",
    "size_label": "2 seater",
    "variant_width": 160,
    "price": 18999,
    "made_to_order": "Yes",
}

GST_RATES = [0, 5, 18, 40]
# Offered before QNC's own are in the database. An import adds the ones that are used.
MATERIALS = [
    "Steel", "Teak wood", "Sheesham wood", "Rubber wood", "Engineered wood", "Plywood", "Fabric",
    "Velvet", "Leatherette", "Leather", "Glass", "Plastic",
]  # fmt: skip
COLOURS = {
    "Beige": "#D9C7A7", "Black": "#1F1F1F", "Blue": "#2F5D8C", "Brown": "#6B4A32",
    "Cream": "#E8DDC6", "Green": "#4F7355", "Grey": "#8A8D8F", "Ivory": "#F3EEDF",
    "Maroon": "#6E2433", "Navy": "#26364F", "Orange": "#D9742B", "Pink": "#DDA0AB",
    "Red": "#B3312C", "Rust": "#A2512E", "Teak": "#A06A3A", "Walnut": "#5A3E2B",
    "White": "#FFFFFF", "Yellow": "#E3B23C",
}  # fmt: skip


def same(text: str) -> str:
    """Equal for names that the database treats as equal: capitals, accents and spaces."""
    plain = unicodedata.normalize("NFKD", text)
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", plain).strip().casefold()


def category_label(category) -> str:
    return f"{category.parent.name} > {category.name}"


def categories(preview: bool | None = None) -> dict[str, Category]:
    """{label: sub-category}. Those in the database first, then the preview menu's that are not
    there yet, unsaved: an import adds the ones that a product uses. Once the site shows the
    database, its own list is complete and the preview menu's are no longer offered (unless
    preview is True)."""
    if preview is None:
        preview = settings.CATALOGUE_SOURCE == "sample"
    saved = list(Category.objects.exclude(parent=None).select_related("parent"))
    tops = {top.slug: top for top in Category.objects.filter(parent=None)}
    found = {category_label(category): category for category in saved}
    paths = {category.path for category in saved}
    for link in TOP_LINKS if preview else []:
        top = tops.get(link.get("category"))
        if not top:
            continue
        names = [(group, name) for group, names in link["groups"] or [] for name in names]
        for order, (group, name) in enumerate(names, start=1):
            slug = subcategory_slug(top.slug, name)
            if f"{top.slug}/{slug}" not in paths:
                new = Category(
                    parent=top, name=name, slug=slug, menu_group=group, menu_order=order,
                    sort_order=order,
                )  # fmt: skip
                found.setdefault(category_label(new), new)
    tops_order = {top.pk: (top.sort_order, top.name) for top in tops.values()}
    return dict(sorted(found.items(), key=lambda item: (tops_order[item[1].parent_id], item[0])))


def lists() -> dict[str, list]:
    """The Lists sheet: {heading: values}."""
    materials = {same(name): name for name in [*MATERIALS, *_names(Material)]}
    colours = {same(name): name for name in [*COLOURS, *_names(Colour)]}
    return {
        "Category": list(categories()),
        "Sold by": list(Unit.values),
        "GST rate (%)": GST_RATES,
        "Tax code type": [value.upper() for value in CodeType.values],
        "Yes or No": ["Yes", "No"],
        "Material": sorted(materials.values(), key=str.casefold),
        "Colour": sorted(colours.values(), key=str.casefold),
    }


def _names(model):
    return model.objects.values_list("name", flat=True)
