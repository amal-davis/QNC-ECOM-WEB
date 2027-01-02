"""The sample catalogue as rows in the database, for the tests that run on both sources and for
tools/layout_check.py. Written in bulk, past the rules in save(), because those have tests of
their own and a thousand products must take a second."""

from decimal import Decimal

from django.db.models import QuerySet

from catalog import sample
from catalog.models import Category, Material, Product, ProductImage, ProductVariant
from core.nav_sample import TOP_LINKS, subcategory_slug


def bulk(model, rows):
    QuerySet(model).bulk_create(rows, batch_size=500)


def copy_menu() -> dict[str, Category]:
    """The preview menu's sub-categories and the sample texts. Returns {path: category}."""
    tops = {top.slug: top for top in Category.objects.filter(parent=None)}
    for slug, (name, intro, description) in sample.CATEGORIES.items():
        tops[slug].name, tops[slug].intro, tops[slug].seo_description = name, intro, description
    QuerySet(Category).bulk_update(tops.values(), ["name", "intro", "seo_description"])
    rows = []
    for link in TOP_LINKS:
        names = [(group, name) for group, names in link["groups"] or [] for name in names]
        for order, (group, name) in enumerate(names, start=1):
            slug = subcategory_slug(link["category"], name)
            rows.append(
                Category(
                    parent=tops[link["category"]], name=name, slug=slug,
                    path=f"{link['category']}/{slug}", menu_group=group, menu_order=order,
                )
            )  # fmt: skip
    bulk(Category, rows)
    return {category.path: category for category in Category.objects.all()}


def add_products(rows, pictures=0) -> list[Product]:
    """rows: dicts of Product fields, with price, and optionally mrp, track_stock, stock_qty."""
    first = Product.objects.count() + 1
    products, prices = [], {}
    for number, row in enumerate(rows, start=first):
        row = {"track_stock": True, "stock_qty": 5, "mrp": None, **row}
        sku = f"DB-{number:05}"
        prices[sku] = {key: row.pop(key) for key in ("price", "mrp", "track_stock", "stock_qty")}
        defaults = {
            "slug": f"product-{number}", "is_active": True, "hsn_code": "9403",
            "code_type": "hsn", "gst_rate": 18,
        }  # fmt: skip
        products.append(Product(sku=sku, **{**defaults, **row}))
    bulk(Product, products)
    saved = list(Product.objects.filter(sku__in=prices).order_by("pk"))
    bulk(
        ProductVariant,
        [
            ProductVariant(product=p, sku=f"{p.sku}-STD", is_default=True, **prices[p.sku])
            for p in saved
        ],
    )
    images = [
        ProductImage(
            product=p, original="x.jpg", alt_text=f"Photo {n}", sort_order=n, width=2000,
            height=2000, status="ready", sizes_key=f"{p.pk}-{n}", widths=[400, 800, 1200, 2000],
        )
        for p in saved
        for n in range(pictures)
    ]  # fmt: skip
    bulk(ProductImage, images)
    return saved


def copy_samples() -> dict[int, Decimal]:
    """Every sample product, in the same order. Returns {product id: its sample MRP}, for
    catalog.database.prior_prices: in the database an MRP is never a discount."""
    places = copy_menu()
    samples = sample.sample_products()
    names = sorted({p.material for p in samples})
    bulk(Material, [Material(name=name, slug=f"m-{n}") for n, name in enumerate(names)])
    materials = {material.name: material for material in Material.objects.all()}
    saved = add_products(
        ({
            "name": p.name, "slug": p.slug, "category": places[f"{p.category}/{p.sub}"],
            "material": materials[p.material], "size_text": p.size, "price": p.price,
            "mrp": p.price * 2, "track_stock": not p.made_to_order,
        }
        for p in samples),
        pictures=2,
    )  # fmt: skip
    return {row.pk: p.mrp for row, p in zip(saved, samples, strict=True) if p.mrp}
