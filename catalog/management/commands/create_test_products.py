"""python manage.py create_test_products: made-up products in the database, to see the shop with
CATALOGUE_SOURCE=database on your own computer. Development only. Nothing runs it automatically.

They go through the real rules: SKUs, picture sizes and the checks before publishing. Their names
start with "Test" and their SKUs with TEST-. The HSN code and GST rate are placeholders, never tax
advice. SKUs are permanent, so the products can be archived in the admin but not removed."""

import io
from decimal import Decimal

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from PIL import Image

from accounts.management.commands.create_sample_login import refusal
from catalog import product_pictures, publishing
from catalog.models import Category, Material, Product, ProductImage, ProductVariant
from catalog.spreadsheet.columns import categories

PHOTOS = {"steel": (118, 134, 150), "wooden": (160, 106, 58), "sofas": (47, 93, 140),
          "kids": (226, 178, 60), "accessories": (79, 115, 85)}  # fmt: skip
DEFAULT = 30


def photo(rgb, number) -> ContentFile:
    """A plain square photo: a coloured box on a light background."""
    picture = Image.new("RGB", (1200, 1200), (240, 242, 244))
    edge = 200 + number % 5 * 40  # so no two products of a colour look quite the same
    picture.paste(rgb, (edge, edge, 1200 - edge, 1050))
    out = io.BytesIO()
    picture.save(out, "JPEG", quality=90)
    return ContentFile(out.getvalue(), f"test-{number}.jpg")


def preview_categories() -> list[Category]:
    """The preview menu's sub-categories, added to the database where they are missing."""
    found = []
    for category in categories(preview=True).values():
        if category.pk is None:
            category.save()
        found.append(category)
    return found


class Command(BaseCommand):
    help = (
        "Development only: adds made-up products and the preview menu's sub-categories to the "
        "database, to try CATALOGUE_SOURCE=database with. It refuses on staging and production."
    )

    def add_arguments(self, parser):
        parser.add_argument("--count", type=int, default=DEFAULT, help=f"Default: {DEFAULT}.")

    def handle(self, *args, **options):
        if reason := refusal():
            raise CommandError(
                f"Refused: test products are for development only, and {reason}. "
                "Nothing was changed."
            )
        subs = preview_categories()
        # The last sub-category of each top one stays empty, to see that page too.
        last = {sub.parent_id: sub.pk for sub in subs}
        subs = [sub for sub in subs if sub.pk != last[sub.parent_id]]
        steel, _ = Material.objects.get_or_create(slug="steel", defaults={"name": "Steel"})
        made = 0
        for number in range(1, options["count"] + 1):
            sku = f"TEST-{number:04}"
            if Product.objects.filter(sku=sku).exists():
                continue
            # Spread over the top categories rather than filling the first.
            sub = subs[(number * 7) % len(subs)]
            self.make(number, sku, sub, subs, steel)
            made += 1
        self.stdout.write(
            f"{made} test products made, {options['count'] - made} were there already."
        )

    def make(self, number, sku, sub, subs, steel):
        product = Product.objects.create(
            sku=sku,
            name=f"Test {sub.name.lower()} {number}",
            slug=f"test-product-{number}",
            category=sub,
            material=steel if sub.parent.slug == "steel" else None,
            hsn_code="9403",
            code_type="hsn",
            gst_rate=18,
            is_featured=number % 10 == 0,
        )
        if number % 6 == 0:
            product.also_in.add(subs[(number * 7 + 1) % len(subs)])
        ProductVariant.objects.create(
            product=product,
            sku=f"{sku}-STD",
            price=Decimal(900 + number * 1850),
            track_stock=number % 5 != 0,
            stock_qty=0 if number % 7 == 0 else 4,
        )
        picture = ProductImage(product=product, original=photo(PHOTOS[sub.parent.slug], number))
        picture.save()  # Makes the sizes too, unless a Celery worker is to do it later.
        picture.refresh_from_db()
        if not picture.is_ready:
            product_pictures.make(picture.pk)
        publishing.publish(product)
