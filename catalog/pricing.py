"""Today's price and tax details for store variants (INTEGRATION.md section 12 and C12).

get_variant_prices() is for code on the server: the planner calls it once per estimate with
every store SKU in the design. It has no public URL.

S1: it reads the sample catalogue and its placeholder tax codes (catalog.sample), and only while
SHOW_SAMPLE_CONTENT is True. S2 replaces the inside with one query on ProductVariant, its
product and the live offers. The signature and the output stay the same (DATA_MODEL.md section
4, "Pricing"), so nothing changes for the planner.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings

from catalog import sample
from core.units import DEFAULT_UNIT

MAX_SKUS = 500
PAISA = Decimal("0.01")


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
    if not getattr(settings, "SHOW_SAMPLE_CONTENT", False):
        return {}  # Until S2.
    return {
        sku: _sample_price(page.product, variant)
        for sku, (page, variant) in sample.variants_by_sku(skus).items()
    }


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
