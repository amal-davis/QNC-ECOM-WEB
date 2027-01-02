"""What a variant costs today. This module is the only place that says so (PRD section 3, rule 3).

get_price() and get_prices() are for the shop, the product page and the cart. There are no offers
yet, so the selling price is the variant's own price. Offers will change it here.

get_variant_prices() is for the 3D planner (INTEGRATION.md section 12 and C12), which calls it once
per estimate with every store SKU in the design. It has no public URL. Where CATALOGUE_SOURCE is
"database" it reads the real products, whatever SHOW_SAMPLE_CONTENT is. Otherwise it reads the
sample catalogue with its placeholder tax codes, and only while SHOW_SAMPLE_CONTENT is True.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings

from catalog import sample
from core.units import DEFAULT_UNIT

MAX_SKUS = 500
PAISA = Decimal("0.01")


@dataclass(frozen=True)
class Price:
    list_price: Decimal
    selling_price: Decimal  # what the customer pays today


def get_prices(variants) -> dict[int, Price]:
    """{variant id: its price}, for a list of ProductVariant rows."""
    return {variant.pk: Price(variant.price, variant.price) for variant in variants}


def get_price(variant) -> Price:
    return get_prices([variant])[variant.pk]


@dataclass(frozen=True)
class VariantPrice:
    unit_price: Decimal  # 2 places: what the customer pays today, before any coupon or delivery
    price_includes_tax: bool
    hsn_code: str
    code_type: str  # "hsn" or "sac"
    gst_rate: Decimal  # a percentage
    unit: str  # one of core.units.Unit (C2)
    is_available: bool  # False: inactive, or tracked and out of stock. Made to order is True.


def get_variant_prices(skus: list[str]) -> dict[str, VariantPrice]:
    """The price of each variant, by SKU. SKUs that are not a store variant's are left out, and
    a SKU must match exactly, capitals included. One lookup for the whole list.

    Raises ValueError for anything but a list of strings, and for more than MAX_SKUS.
    """
    if not isinstance(skus, list) or not all(isinstance(sku, str) for sku in skus):
        raise ValueError("'skus' must be a list of strings.")
    if len(skus) > MAX_SKUS:
        raise ValueError(f"'skus' has {len(skus)} SKUs. The most in one call is {MAX_SKUS}.")
    if settings.CATALOGUE_SOURCE == "database":
        return _database_prices(skus)
    if not getattr(settings, "SHOW_SAMPLE_CONTENT", False):
        return {}
    return {
        sku: _sample_price(page.product, variant)
        for sku, (page, variant) in sample.variants_by_sku(skus).items()
    }


def _database_prices(skus) -> dict[str, VariantPrice]:
    """Hidden and archived variants are in the result, as not available. A product whose tax code
    or GST rate is still blank was never published, and has no price to give: it is left out."""
    from catalog.models import ProductVariant  # the planner may import this module early

    found = ProductVariant.objects.only(
        "sku", "price", "track_stock", "stock_qty", "is_active", "product__is_active",
        "product__hsn_code", "product__code_type", "product__gst_rate", "product__unit",
    ).by_sku(skus)  # fmt: skip
    prices = get_prices(found.values())
    result = {}
    for sku in dict.fromkeys(skus):  # in the order asked for
        variant = found.get(sku)
        if variant is None or not variant.product.hsn_code or variant.product.gst_rate is None:
            continue
        product = variant.product
        result[sku] = VariantPrice(
            unit_price=prices[variant.pk].selling_price.quantize(PAISA),
            price_includes_tax=True,  # Every store price includes GST (PRD D1).
            hsn_code=product.hsn_code,
            code_type=product.code_type,
            gst_rate=product.gst_rate,
            unit=str(product.unit),
            is_available=variant.is_available,
        )
    return result


def _sample_price(product, variant) -> VariantPrice:
    hsn_code, code_type, gst_rate = sample.sample_tax(product)
    return VariantPrice(
        unit_price=variant.price.quantize(PAISA, rounding=ROUND_HALF_UP),
        price_includes_tax=True,  # Every store price includes GST (PRD D1).
        hsn_code=hsn_code,
        code_type=code_type,
        gst_rate=gst_rate,
        unit=DEFAULT_UNIT.value,
        is_available=variant.available,
    )
