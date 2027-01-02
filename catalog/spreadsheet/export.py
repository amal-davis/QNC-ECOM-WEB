"""The products in the shop, as rows of the spreadsheet."""

from decimal import Decimal
from pathlib import PurePosixPath

from catalog.models import Product
from catalog.spreadsheet.check import size_text
from catalog.spreadsheet.columns import BY_KEY, VARIANT_KEYS, category_label


def _cell(column, row):
    """A model field's value as it is typed in the sheet."""
    value = getattr(row, column.field)
    if value is None:
        return None
    if column.kind == "cm":
        value = Decimal(value) / 10
    if column.kind == "code_type":
        return value.upper()
    if column.kind == "yes_no":
        return "Yes" if value else "No"
    if column.key in ("material", "colour"):
        return value.name
    return value


def rows() -> tuple[list[dict], list[str]]:
    """One row for each variant, by SKU, with the product's columns on every row. Also the codes
    of products that have no variant: the spreadsheet has no row for them."""
    products = (
        Product.objects.select_related("category__parent", "material", "colour")
        .prefetch_related("also_in__parent", "dimensions", "images", "variants")
        .order_by("sku")
    )
    made, empty = [], []
    for product in products:
        shared = {
            key: _cell(column, product)
            for key, column in BY_KEY.items()
            if column.field and key not in VARIANT_KEYS and key != "category"
        }
        images = [image for image in product.images.all() if image.variant_id is None]
        alts = [image.alt_text.replace(";", ",") for image in images]
        shared |= {
            "code": product.sku,
            "category": category_label(product.category),
            "also_in": "; ".join(category_label(c) for c in product.also_in.all()),
            "colour_square": product.colour.hex if product.colour else None,
            "other_sizes": size_text(
                [(d.label, d.value_mm) for d in product.dimensions.all() if d.variant_id is None]
            ),
            "pictures": "; ".join(PurePosixPath(image.original.name).name for image in images),
            "alt_text": "; ".join(alts) if any(alts) else None,
        }
        variants = list(product.variants.all())
        if not variants:
            empty.append(product.sku)
        for variant in variants:
            made.append(
                shared
                | {
                    key: _cell(BY_KEY[key], variant)
                    for key in VARIANT_KEYS
                    if key != "sku" and BY_KEY[key].field
                }
                | {
                    "sku": variant.sku,
                    "made_to_order": "No" if variant.track_stock else "Yes",
                    "default": "Yes" if variant.is_default else "No",
                }
            )
    return made, empty
