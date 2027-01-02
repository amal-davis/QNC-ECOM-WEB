"""The one way a store price changes, and the record of every price a customer could have paid
(DATA_MODEL.md section 4, "Prior price and price history").

A PriceHistory row is open (ends_at empty) while a variant is on sale at that price: the variant
and its product are both active. A new price closes it and opens another; hiding the product
closes it. So a draft's price is never in the history, and the time a product was hidden is a gap.

ProductVariant.save() and Product.save() call sync() themselves, in the same transaction as the
change, so the admin, the import and any other code are all covered. The models refuse the ways
round it: QuerySet.update() of these fields, and bulk_create().
"""

from django.db import transaction
from django.utils import timezone


def set_price(variant, price):
    """Change what a variant costs (rupees, GST included), and record it. Raises ValidationError
    for a price that isn't an exact amount above 0 with at most 2 decimal places."""
    variant.price = price
    variant.save(update_fields=["price", "updated_at"])


def sync(product_id) -> None:
    """Make the open rows of a product's variants match what is on sale now. Does nothing when
    they already do. Call it in the transaction that changed the price or the visibility."""
    from catalog.models import PriceHistory, Product, ProductVariant

    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("sync() must run in the transaction that changes the price.")
    # Everything that changes a product's prices waits here, so periods can't overlap.
    product = Product.objects.select_for_update().get(pk=product_id)
    variants = ProductVariant.objects.filter(product=product).values_list(
        "pk", "price", "is_active"
    )
    open_rows = {
        row.variant_id: row
        for row in PriceHistory.objects.filter(variant__product=product, ends_at=None)
    }
    now = timezone.now()
    for pk, price, is_active in variants:
        on_sale = product.is_active and is_active
        row = open_rows.get(pk)
        if row and on_sale and row.price == price:
            continue
        # Never before the last change, even if the server's clock was put back.
        at = max(now, row.starts_at) if row else now
        if row:
            row.close(at)
        if on_sale:
            PriceHistory.objects.create(variant_id=pk, price=price, starts_at=at)
