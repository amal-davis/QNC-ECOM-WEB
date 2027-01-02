"""Saving a checked spreadsheet: all of it, or nothing."""

from django.core.files import File
from django.db import transaction
from django.utils.text import slugify

from catalog.models import Colour, Material, ProductDimension, ProductImage
from catalog.spreadsheet.check import Plan


def save(plan: Plan) -> None:
    """Save every product of a plan that has no errors. On any problem nothing is kept, and the
    photos copied so far are removed from the storage."""
    if plan.errors:
        raise ValueError("A file with errors is never imported.")
    if plan.waiting:
        raise ValueError("A product with only a suggested category is never imported.")
    copied: list[ProductImage] = []
    try:
        with transaction.atomic():
            for product in plan.products:
                _save_product(product, copied)
    except BaseException:
        for image in copied:
            if image.original and image.original._committed:
                image.original.storage.delete(image.original.name)
        raise


def _save_new(item):
    """A category, material or colour that this import adds. Products share the same one."""
    if item is None or item.pk:
        return
    if isinstance(item, (Material, Colour)):
        base = slug = slugify(item.name)[:55] or "item"
        number = 2
        while type(item).objects.filter(slug=slug).exists():
            slug = f"{base}-{number}"
            number += 1
        item.slug = slug
    item.save()


def _save(row, new, fields):
    """An existing row saves only what changed, so that stock sold meanwhile is not undone."""
    if new:
        row.save()
    elif fields:
        row.save(update_fields=[*fields, "updated_at"])


def _save_product(plan, copied):
    product = plan.product
    for item in (product.category, product.material, product.colour, *(plan.also_in or ())):
        _save_new(item)
    _save(product, plan.new, plan.fields)
    if plan.also_in is not None:
        product.also_in.set(plan.also_in)
    if plan.sizes is not None:
        product.dimensions.filter(variant=None).delete()
        for order, (label, mm) in enumerate(plan.sizes):
            ProductDimension.objects.create(
                product=product, label=label, value_mm=mm, sort_order=order
            )

    variants = {None: None}
    used = [] if plan.new else list(product.variants.values_list("sort_order", flat=True))
    order = max(used, default=-1)
    for row in plan.variants:
        if row.new:
            order += 1
            row.variant.product = product
            row.variant.sort_order = order
        _save(row.variant, row.new, row.fields)
        variants[row.variant.sku] = row.variant

    for owner, pictures in plan.pictures.items():
        _save_pictures(product, variants[owner], pictures, copied)


def _save_pictures(product, variant, pictures, copied):
    kept = [picture.image.pk for picture in pictures if picture.image]
    for old in product.images.filter(variant=variant).exclude(pk__in=kept):
        old.delete()
    # The product's own photos come before those of its variants.
    first = 0 if variant is None else 1000
    for order, picture in enumerate(pictures, start=first):
        image = picture.image
        if image:
            image.sort_order = order
            if picture.alt is not None:
                image.alt_text = picture.alt
            image.save(update_fields=["sort_order", "alt_text", "updated_at"])
            continue
        image = ProductImage(
            product=product, variant=variant, sort_order=order, alt_text=picture.alt or ""
        )
        copied.append(image)
        with picture.path.open("rb") as file:
            image.original = File(file, name=picture.path.name)
            image.save()
        if image.sha256 != picture.sha256:
            raise RuntimeError(f"{picture.path.name} changed during the import. Run it again.")
