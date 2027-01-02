"""Putting a product on the website, hiding it and archiving it (docs/S2_PLAN.md, milestone 3).

A product is hidden, on the website (is_active) or archived (archived_at). Products are never
deleted: an archived one leaves the admin's ordinary list, and can be taken out again. Use these
functions rather than setting the fields: they check the product and lock it.
"""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from catalog.models import Product, ProductImage
from core.units import Unit


def problems(product) -> list[str]:
    """What must be done before the product can be on the website, or []. Uses prefetched variants
    and images, so that a list of products can show it."""
    found = []
    if not product.hsn_code or not product.code_type:
        found.append("Fill in the tax code (HSN or SAC) and its type.")
    if product.gst_rate is None:
        found.append("Fill in the GST rate.")
    if product.unit not in Unit.values:
        found.append("Choose the unit it is sold by.")
    images = list(product.images.all())
    if not any(image.is_ready for image in images):
        if not images:
            found.append("Add a picture.")
        elif any(image.status == ProductImage.Status.WAITING for image in images):
            found.append("The picture is still being prepared. Wait a minute and try again.")
        else:
            found.append("The picture could not be prepared. Upload it again.")
    if not any(variant.is_active for variant in product.variants.all()):
        found.append("Add a variant, or tick Active on one.")
    return found


def _locked(product):
    return Product.objects.select_for_update().get(pk=product.pk)


def _save(row, product):
    row.save(update_fields=["is_active", "archived_at", "updated_at"])
    product.is_active, product.archived_at = row.is_active, row.archived_at


@transaction.atomic
def publish(product) -> None:
    """Show the product on the website, which starts its price history. Raises ValidationError
    with every problem, and then changes nothing."""
    row = _locked(product)
    found = problems(row)
    if row.archived_at:
        found.insert(0, "Take it out of the archive first.")
    if found:
        raise ValidationError(found)
    row.is_active = True
    _save(row, product)


@transaction.atomic
def hide(product) -> None:
    row = _locked(product)
    row.is_active = False
    _save(row, product)


@transaction.atomic
def archive(product) -> None:
    """Hide the product and put it away."""
    row = _locked(product)
    row.is_active = False
    row.archived_at = row.archived_at or timezone.now()
    _save(row, product)


@transaction.atomic
def restore(product) -> None:
    """Take the product out of the archive. It stays hidden."""
    row = _locked(product)
    row.archived_at = None
    _save(row, product)
