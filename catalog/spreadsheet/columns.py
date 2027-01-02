"""The spreadsheet's columns, in order, and the values that its dropdowns offer."""

import re
import unicodedata
from dataclasses import dataclass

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
    needed: str = ""  # "Always", "New products" or "New variants". Blank: optional.
    field: str = ""  # The model field, when it is one. Its value goes there as it is.
    choices: str = ""  # A list on the Lists sheet.
    strict: bool = False  # Excel refuses anything that is not in the list.
    width: int = 16
    clears: bool = True  # Whether CLEAR may empty it.

    @property
    def is_text(self) -> bool:
        """Excel must keep what is typed: a code such as 0401 keeps its zero."""
        return self.kind not in ("money", "whole", "rate", "cm")


P, S, T, V, I = "Product", "Sizes", "Tax and legal", "Variant", "Pictures"  # noqa: E741
NEW_PRODUCT, NEW_VARIANT = "New products", "New variants"

COLUMNS = [
    Column(
        "code", "Product code", P, "code",
        "Your code for the product. The same code on every row of the product. Capital letters, "
        "numbers and hyphens only. It can never be changed or used again.",
        "EXAMPLE-01", "Always", width=18, clears=False,
    ),
    Column(
        "name", "Name", P, "text", "The product's name, as customers will read it.",
        "Three seater fabric sofa, grey", NEW_PRODUCT, "name", width=34, clears=False,
    ),
    Column(
        "category", "Category", P, "category",
        "Choose from the list. If the right one is missing, tell us and we will add it.",
        "Sofas > 3 seater sofas", NEW_PRODUCT, "category", "Category", True, 30, False,
    ),
    Column(
        "also_in", "Other categories", P, "categories",
        "Other categories that should show this product too. Copy them from the Lists sheet and "
        "put a semicolon between them.",
        "Sofas > Fabric sofas", width=30,
    ),
    Column(
        "short_description", "Short description", P, "text",
        "One or two sentences. At most 250 letters.",
        "A comfortable three seater with washable cushion covers.", "", "short_description",
        width=34,
    ),
    Column(
        "description", "Description", P, "text",
        "The full description. Press Alt and Enter for a new line.",
        "A sofa for everyday use, with a solid wood frame.", "", "description", width=44,
    ),
    Column(
        "key_features", "Key features", P, "lines", "One on each line (Alt and Enter).",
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
        "Only for a colour that is not in the list: the colour of its small square on the website, "
        "such as #26364F. Leave it blank if you are not sure, and tell us the colour.",
        "", clears=False,
    ),
    Column(
        "finish", "Finish", P, "text", "Such as Matt or Powder-coated.",
        "Woven fabric", "", "finish",
    ),
    Column(
        "family", "Same item in other colours", P, "slug",
        "The same word on each product that is one item in a different colour. The website then "
        "links them to each other.",
        "three-seater-fabric-sofa", "", "family", width=26,
    ),
    Column(
        "size_text", "Size on the card", P, "text",
        "A few words that show on the product's card.", "3 seater", "", "size_text",
    ),
    Column("width", "Width (cm)", S, "cm", "Numbers only, in centimetres.", 210, "", "width_mm"),
    Column("depth", "Depth (cm)", S, "cm", "Numbers only, in centimetres.", 90, "", "depth_mm"),
    Column("height", "Height (cm)", S, "cm", "Numbers only, in centimetres.", 85, "", "height_mm"),
    Column(
        "other_sizes", "Other sizes (cm)", S, "sizes",
        "A name, a colon and centimetres, with a semicolon between sizes.",
        "Seat height: 44; Seat depth: 56", width=32,
    ),
    Column(
        "hsn_code", "Tax code", T, "code", "The HSN or SAC code, from your accountant.",
        "9401", "", "hsn_code",
    ),
    Column(
        "code_type", "Tax code type", T, "code_type", "HSN for goods, SAC for services.",
        "HSN", "", "code_type", "Tax code type",
    ),
    Column(
        "gst_rate", "GST rate", T, "rate",
        "From your accountant. Type the number only: 18, not 18%.", 18, "", "gst_rate", "GST rate",
    ),
    Column(
        "unit", "Sold by", T, "unit",
        "nos: pieces. set: sets. rft (running feet) and sqft (square feet) are for the 3D planner "
        "only, and do not show in the shop. Blank means nos.",
        "nos", "", "unit", "Sold by", True, clears=False,
    ),
    Column(
        "country_of_origin", "Country of origin", T, "text", "The country it was made in.",
        "India", "", "country_of_origin",
    ),
    Column(
        "importer", "Importer", T, "text",
        "For imported goods only: the importer's name and full address.",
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
        "sku", "SKU", V, "code",
        "The code of this size or version. Each row has its own, and it can't be the product code "
        "itself. For a product with one version, add -STD to the product code.",
        "EXAMPLE-01-3S", "Always", width=20, clears=False,
    ),
    Column(
        "size_label", "This size or version", V, "text",
        "What its choice button says. Blank for a product with one version.",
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
        "price", "Price", V, "money", "In rupees, with GST included. What the customer pays.",
        24999, NEW_VARIANT, "price", clears=False,
    ),
    Column(
        "mrp", "MRP", V, "money",
        "The maximum retail price, if it has one. For your records: the website does not show it "
        "as a discount.",
        27999, "", "mrp",
    ),
    Column(
        "stock", "Stock", V, "whole",
        "How many you have now. Used for new rows only: later changes are made in the website's "
        "admin.",
        4, "", "stock_qty", clears=False,
    ),
    Column(
        "made_to_order", "Made to order", V, "yes_no",
        "Yes: customers can order it with no stock. Blank means No.",
        "No", "", "", "Yes or No", True, clears=False,
    ),
    Column(
        "lead_time_days", "Days to make", V, "whole",
        "For made to order, only if you want customers to see it: the real number of days.",
        "", "", "lead_time_days",
    ),
    Column(
        "default", "Shown first", V, "yes_no",
        "Yes on the one version that the page shows first. Blank everywhere: the first row.",
        "Yes", "", "", "Yes or No", True, clears=False,
    ),
    Column(
        "active", "Active", V, "yes_no",
        "No: customers can't see or buy this version. Blank means Yes. New products stay hidden "
        "until we have checked them with you.",
        "Yes", "", "is_active", "Yes or No", True, clears=False,
    ),
    Column(
        "pictures", "Pictures", I, "files",
        "The file names in the order to show them, with a semicolon between them. Or leave it "
        "blank and name the files by code: EXAMPLE-01_1.jpg, EXAMPLE-01_2.jpg. Files named by SKU, "
        "such as EXAMPLE-01-3S_1.jpg, belong to that version.",
        "grey-sofa-front.jpg; grey-sofa-side.jpg", width=36,
    ),
    Column(
        "alt_text", "What the pictures show", I, "alts",
        "A few words for each picture, in the same order, with a semicolon between them. They are "
        "read aloud to people who can't see the picture.",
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


def categories() -> dict[str, Category]:
    """{label: sub-category}. Those in the database first, then the preview menu's that are not
    there yet, unsaved: an import adds the ones that a product uses."""
    saved = list(Category.objects.exclude(parent=None).select_related("parent"))
    tops = {top.slug: top for top in Category.objects.filter(parent=None)}
    found = {category_label(category): category for category in saved}
    paths = {category.path for category in saved}
    for link in TOP_LINKS:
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
        "GST rate": GST_RATES,
        "Tax code type": [value.upper() for value in CodeType.values],
        "Yes or No": ["Yes", "No"],
        "Material": sorted(materials.values(), key=str.casefold),
        "Colour": sorted(colours.values(), key=str.casefold),
    }


def _names(model):
    return model.objects.values_list("name", flat=True)
