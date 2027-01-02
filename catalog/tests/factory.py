"""The sample catalogue as rows in the database, for the tests that run on both sources and for
tools/layout_check.py. Written in bulk, past the rules in save(), because those have tests of
their own and a thousand products must take a second."""

from decimal import Decimal

from django.db.models import QuerySet

from catalog import sample
from catalog.models import (
    Category,
    Colour,
    Material,
    Product,
    ProductDimension,
    ProductImage,
    ProductVariant,
)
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
    """rows: dicts of Product fields, with price, and optionally mrp, track_stock, stock_qty. Or
    variants: a list of dicts of ProductVariant fields, the first one the default. "pictures" in
    a row is its own number of photos."""
    first = Product.objects.count() + 1
    products, variants, photos = [], {}, {}
    for number, row in enumerate(rows, start=first):
        row = {"sku": f"DB-{number:05}", **row}
        sku = row["sku"]
        photos[sku] = row.pop("pictures", pictures)
        own = ("price", "mrp", "track_stock", "stock_qty")
        one = {key: row.pop(key) for key in own if key in row}
        variants[sku] = row.pop("variants", [{"sku": f"{sku}-STD", **one}])
        defaults = {
            "slug": f"product-{number}", "is_active": True, "hsn_code": "9403",
            "code_type": "hsn", "gst_rate": 18,
        }  # fmt: skip
        products.append(Product(**{**defaults, **row}))
    bulk(Product, products)
    saved = list(Product.objects.filter(sku__in=variants).order_by("pk"))
    bulk(
        ProductVariant,
        [
            ProductVariant(
                product=p, **{"stock_qty": 5, "is_default": n == 0, "sort_order": n, **variant}
            )
            for p in saved
            for n, variant in enumerate(variants[p.sku])
        ],
    )
    images = [
        ProductImage(
            product=p, original="x.jpg", sort_order=n, width=2000,
            height=2000, status="ready", sizes_key=f"{p.pk}-{n}", widths=[400, 800, 1200, 2000],
        )
        for p in saved
        for n in range(photos[p.sku])
    ]  # fmt: skip
    bulk(ProductImage, images)
    return saved


def copy_samples(stock=5) -> dict[int, Decimal]:
    """Every sample product, in the same order, with everything on its page. Returns {product id:
    its sample MRP}, for catalog.database.prior_prices: in the database an MRP is never a
    discount."""
    places = copy_menu()
    samples = sample.sample_products()
    for model, names, more in (
        (Material, {p.material for p in samples}, lambda name: {}),
        (Colour, {p.colour for p in samples}, lambda name: {"hex": hex_of(name)}),
    ):
        bulk(model, [model(name=n, slug=f"s-{i}", **more(n)) for i, n in enumerate(sorted(names))])
    materials = {material.name: material for material in Material.objects.all()}
    colours = {colour.name: colour for colour in Colour.objects.all()}
    families = {slug: name for name, slugs in sample.FAMILIES.items() for slug in slugs}
    pages = [sample.product_page(p.slug, samples) for p in samples]
    saved = add_products(
        {
            "sku": page.sku,
            "name": p.name,
            "slug": p.slug,
            "category": places[f"{p.category}/{p.sub}"],
            "material": materials[p.material],
            "colour": colours[p.colour],
            "family": families.get(p.slug, ""),
            "size_text": p.size,
            "finish": page.finish,
            "short_description": page.short_description,
            "description": "\n\n".join(page.description),
            "key_features": "\n".join(page.key_features),
            "care_instructions": "\n".join(page.care),
            "in_the_box": "\n".join(page.in_the_box),
            "option_label": page.option_label,
            **dict(zip(("hsn_code", "code_type", "gst_rate"), p.tax, strict=True)),
            "pictures": len(page.pictures),
            "variants": [
                {
                    "sku": v.sku,
                    "size_label": v.label,
                    "price": v.price,
                    "mrp": v.price * 2,
                    "track_stock": not v.made_to_order,
                    "stock_qty": stock if v.available else 0,
                    "width_mm": v.width_mm,
                    "depth_mm": v.depth_mm,
                    "height_mm": v.height_mm,
                }
                for v in page.variants
            ],
        }
        for p, page in zip(samples, pages, strict=True)
    )
    variants = {v.sku: v for v in ProductVariant.objects.all()}
    bulk(
        ProductDimension,
        [
            ProductDimension(
                product_id=variants[v.sku].product_id, variant=variants[v.sku], label=label,
                value_mm=mm, sort_order=n,
            )
            for page in pages
            for v in page.variants
            for n, (label, mm) in enumerate(v.dimensions)
        ],
    )  # fmt: skip
    return {row.pk: p.mrp for row, p in zip(saved, samples, strict=True) if p.mrp}


def hex_of(name) -> str:
    return sample.COLOUR_HEX.get(name, "#EEF1F4")
