"""The real catalogue for the shop's pages, while CATALOGUE_SOURCE is "database"
(docs/S2_PLAN.md section 5). Filters, sorting and pages are catalog.listing's.

What is listed: products on the website with at least one active variant, sold by number or set
(running and square feet are for the 3D planner only), and in at least one category that is not
hidden. A product is listed in its own category and in every "also in" one.

The price on a card is the variant shown first. A product's MRP is never used: a struck price or
"% off" is always a real prior price, and prior_prices() has none until milestone 8.

A listing reads light rows for every product, so that the filters can count them, and then the
names and pictures of one page's products only. The number of queries never depends on the number
of products.
"""

import logging
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from operator import itemgetter
from typing import NamedTuple
from uuid import uuid4

from django.core.cache import cache
from django.db import transaction
from django.db.models import Case, Exists, OuterRef, Q, When
from django.db.models.signals import m2m_changed, post_delete, post_save
from django.dispatch import receiver
from django.urls import reverse

from catalog.listing import RELATED_LIMIT, PageTexts, SearchText, Shop
from catalog.models import Category, Colour, Material, Product, ProductImage, ProductVariant
from catalog.pricing import get_prices
from catalog.product import LinePage, ProductPage, Variant, shown_first
from core.nav_sample import TOP_LINKS
from core.templatetags.money import percent_off

logger = logging.getLogger(__name__)

# ---------- Categories ----------

CACHE_KEY = "catalog:categories"
SEARCH_KEY = "catalog:search-version"
# Saving a category clears the cache. The timeout limits how long a change made another way waits.
CACHE_TIMEOUT = 300  # seconds
FIELDS = (
    "pk", "parent_id", "name", "slug", "intro", "menu_group", "menu_order", "sort_order",
    "seo_title", "seo_description",
)  # fmt: skip
# LISTED_BY: the fields of a product or variant that decide whether and where it is listed.
# Saving only these leaves the search as it is: a sale changes the stock all day.
NOT_SEARCHED = {"stock_qty", "price", "mrp", "updated_at"}
LISTED_BY = {"is_active", "category", "category_id", "unit"}


def _read_categories() -> list[dict]:
    """The rows, each with "listed": whether any product is listed in it (a sub-category's own or
    "also in" products)."""
    products = Product.objects.in_shop().filter(variants__is_active=True)
    return list(
        Category.objects.filter(is_active=True)
        .annotate(
            listed=Exists(products.filter(category=OuterRef("pk")))
            | Exists(products.filter(also_in=OuterRef("pk")))
        )
        .values(*FIELDS, "listed")
    )


def categories() -> list[dict]:
    """Every category that is not hidden, from the cache if possible. The menu needs them on
    every page."""
    try:
        rows = cache.get(CACHE_KEY)
    except Exception as error:  # noqa: BLE001 - any cache error: read the database instead
        logger.warning("Cache unavailable, reading the categories: %s", type(error).__name__)
        return _read_categories()
    if rows is None:
        rows = _read_categories()
        try:
            cache.set(CACHE_KEY, rows, CACHE_TIMEOUT)
        except Exception as error:  # noqa: BLE001
            logger.warning("Cache unavailable, categories not kept: %s", type(error).__name__)
    return rows


def _delete(key):
    try:
        cache.delete(key)
    except Exception as error:  # noqa: BLE001
        logger.warning("Cache unavailable, %s not cleared: %s", key, type(error).__name__)


def _clear():
    _delete(CACHE_KEY)


def _search_version() -> str | None:
    """A word that every server process shares, and that changes with the products: each process
    keeps its search index until it does. None without the cache: nothing is kept then."""
    try:
        cache.add(SEARCH_KEY, uuid4().hex, CACHE_TIMEOUT)
        return cache.get(SEARCH_KEY)
    except Exception as error:  # noqa: BLE001
        logger.warning("Cache unavailable, the search is indexed again: %s", type(error).__name__)
        return None


def _clear_search():
    _delete(SEARCH_KEY)


@receiver([post_save, post_delete], sender=Category)
@receiver(m2m_changed, sender=Product.also_in.through)
def categories_changed(**kwargs):
    # After commit, so that a reader can't put the old ones back in between.
    transaction.on_commit(_clear)


@receiver([post_save, post_delete], sender=Product)
@receiver([post_save, post_delete], sender=ProductVariant)
def products_changed(update_fields=None, **kwargs):
    """A product that is shown or hidden can fill or empty a sub-category. Stock can't."""
    if update_fields is None or not LISTED_BY.isdisjoint(update_fields):
        transaction.on_commit(_clear)


@receiver([post_save, post_delete], sender=Category)
@receiver([post_save, post_delete], sender=Material)
@receiver([post_save, post_delete], sender=Colour)
@receiver([post_save, post_delete], sender=Product)
@receiver([post_save, post_delete], sender=ProductVariant)
@receiver(m2m_changed, sender=Product.also_in.through)
def search_changed(update_fields=None, **kwargs):
    if update_fields is None or not NOT_SEARCHED.issuperset(update_fields):
        transaction.on_commit(_clear_search)


# ---------- Products ----------

FEATURED = ("-is_featured", "pk")  # the shop's own order


@dataclass
class Item:
    """One product in a listing. See catalog.listing."""

    pk: int
    slug: str
    price: Decimal
    places: set[tuple[str, str]]
    tag: str
    mrp: Decimal | None = None  # the struck price: only ever a real prior price

    @property
    def added(self) -> int:
        return self.pk

    @property
    def discount(self) -> int:
        return percent_off(self.mrp, self.price) or 0


def prior_prices() -> dict[int, Decimal]:
    """{product id: the prior price to strike through}. Milestone 8 reads PriceReduction here."""
    return {}


class VariantRow(NamedTuple):
    """What a card needs of one active variant."""

    price: Decimal
    track_stock: bool
    stock_qty: int
    sku: str
    lead_time_days: int | None

    @property
    def available(self) -> bool:
        return not self.track_stock or self.stock_qty > 0


def _active_variants(which) -> dict[int, list[VariantRow]]:
    """{product id: its active variants}, the one shown first at the start: the default, or the
    first other one when the default has sold out (as ProductPage.default)."""
    found = defaultdict(list)
    rows = ProductVariant.objects.filter(which, is_active=True)
    rows = rows.order_by("-is_default", "sort_order", "pk")
    for product_id, *row in rows.values_list("product_id", *VariantRow._fields):
        found[product_id].append(VariantRow(*row))
    for variants in found.values():
        variants.sort(key=lambda variant: not variant.available)
    return dict(found)


def _item(pk, slug, variants, places, prior) -> Item:
    first = variants[0]
    if not first.available:
        tag = "Out of stock"
    else:
        tag = "" if first.track_stock else "Made to order"
    return Item(pk, slug, first.price, places, tag, prior.get(pk))


def _pictures(**which):
    """Photos that are ready, in order, without those of a variant that is not active."""
    return ProductImage.objects.ready().filter(**which).exclude(variant__is_active=False)


def _in_categories(ids) -> Q:
    """Products whose main category, or an "also in" one, is among these."""
    also = Product.also_in.through.objects.filter(product_id=OuterRef("pk"), category_id__in=ids)
    return Q(category_id__in=ids) | Q(Exists(also))


# ---------- The product page ----------


@dataclass
class PageProduct:
    """ProductPage.product."""

    pk: int
    name: str
    slug: str
    category: str
    sub: str
    sub_id: int
    material: str
    colour: str
    tax: tuple[str, str, Decimal]  # HSN or SAC code, "hsn" or "sac", and the GST rate


def _page_product(product, place) -> PageProduct:
    top, sub = place
    return PageProduct(
        pk=product.pk,
        name=product.name,
        slug=product.slug,
        category=top["slug"],
        sub=sub["slug"],
        sub_id=sub["pk"],
        material=product.material.name if product.material else "",
        colour=product.colour.name if product.colour else "",
        tax=(product.hsn_code, product.code_type, product.gst_rate),
    )


def _lines(text) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def _labels(variants) -> list[str]:
    """What the choice buttons say: the sizes, or the names or colours when those tell the
    variants apart and the sizes don't. One variant needs no label."""
    if len(variants) == 1:
        return [""]
    names = [variant.name for variant in variants]
    colours = [variant.colour.name if variant.colour else "" for variant in variants]
    sizes = [variant.size_label for variant in variants]
    for labels in (sizes, names, colours):
        if all(labels) and len(set(labels)) == len(labels):
            return labels
    return [
        name or " ".join(filter(None, (colour, size))) or variant.sku
        for variant, name, colour, size in zip(variants, names, colours, sizes, strict=True)
    ]


def _dimensions(sizes, variant) -> list[tuple[str, int]]:
    """The other sizes of a variant. Its own replaces the product's with the same label."""
    found = {}
    for size in sorted(sizes, key=lambda size: size.variant_id is not None):
        if size.variant_id in (None, variant.pk):
            found[size.label] = size.value_mm
    return list(found.items())


def _page_variants(product, rows, images, sizes=()) -> list[Variant]:
    """A product's active variants as its page and the cart show them. images: the product's
    photos in the gallery's order."""
    own = {}  # {variant id: the place of its first photo}
    for index, image in enumerate(images):
        own.setdefault(image.variant_id, index)
    prices = get_prices(rows)
    variants = [
        Variant(
            sku=row.sku,
            label=label,
            price=prices[row.pk].selling_price,
            mrp=None,
            available=not row.track_stock or row.stock_qty > 0,
            made_to_order=not row.track_stock,
            lead_time_days=row.lead_time_days,
            width_mm=row.width_mm or product.width_mm,
            depth_mm=row.depth_mm or product.depth_mm,
            height_mm=row.height_mm or product.height_mm,
            dimensions=_dimensions(sizes, row),
            is_default=row.is_default,
            picture=own.get(row.pk),
            stock=row.stock_qty if row.track_stock else None,
        )
        for row, label in zip(rows, _labels(rows), strict=True)
    ]
    # The same struck price as on its card. Milestone 8 gives each variant its own.
    shown_first(variants).mrp = prior_prices().get(product.pk)
    return variants


def _gallery(product, images) -> list[dict]:
    return [
        image.picture(f"{product.name}, picture {index + 1}" if index else product.name)
        for index, image in enumerate(images)
    ]


def _option_label(product, rows) -> str:
    return (product.option_label or "Option") if len(rows) > 1 else ""


class DatabaseShop(Shop):
    """Make one for each request: it keeps the categories and products that it has read."""

    def __init__(self):
        rows = categories()
        self._tops = sorted(
            (row for row in rows if row["parent_id"] is None),
            key=lambda row: (row["sort_order"], row["name"]),
        )
        self._subs = {top["pk"]: [] for top in self._tops}
        ordered = sorted(rows, key=lambda row: (row["menu_order"], row["sort_order"], row["name"]))
        for row in ordered:
            if row["parent_id"] in self._subs:  # not one whose top category is hidden
                self._subs[row["parent_id"]].append(row)
        # {sub-category id: (its top category, itself)}
        self._places = {
            sub["pk"]: (top, sub) for top in self._tops for sub in self._subs[top["pk"]]
        }
        self._items = None

    # ----- Categories -----

    def _top(self, slug):
        return next((top for top in self._tops if top["slug"] == slug), None)

    def category_names(self):
        return [(top["slug"], top["name"]) for top in self._tops]

    def top_links(self):
        return [(top["category"], top["label"]) for top in self.menu_tops() if top["category"]]

    def sub_links(self, category):
        top = self._top(category)
        subs = self._subs[top["pk"]] if top else []
        return [(sub["slug"], sub["name"]) for sub in subs if sub["listed"]]

    def is_empty(self, category, sub):
        top = self._top(category)
        return not any(row["slug"] == sub and row["listed"] for row in self._subs[top["pk"]])

    def page_texts(self, category, sub=None):
        top = self._top(category)
        if top is None:
            return None
        name = top["name"]
        about = top["seo_description"] or top["intro"] or f"Shop {name} online."
        if sub is None:
            return PageTexts(name, None, top["seo_title"] or name, top["intro"], about)
        row = next((row for row in self._subs[top["pk"]] if row["slug"] == sub), None)
        if row is None:
            return None
        return PageTexts(
            name,
            row["name"],
            row["seo_title"] or f"{row['name']} | {name}",
            row["intro"] or top["intro"],
            row["seo_description"] or row["intro"] or f"{row['name']}: {about}",
        )

    def menu_tops(self) -> list[dict]:
        """The top links for core.nav_sample.get_menu, without the empty sub-categories. The five
        launch categories keep their short names and pictures, and Home interior stays the
        last."""
        looks = {top["key"]: top for top in TOP_LINKS}
        found = []
        for top in self._tops:
            slug, name = top["slug"], top["name"]
            groups = {}
            for sub in filter(itemgetter("listed"), self._subs[top["pk"]]):
                groups.setdefault(sub["menu_group"], []).append((sub["name"], sub["slug"]))
            look = looks.get(slug, {})
            # "Kids furniture" is "Kids" in the menu.
            if name not in (look.get("label"), f"{look.get('label')} furniture"):
                look = {
                    "label": name,
                    "short": [(name, False)],
                    "all_label": f"Shop all {name}",
                    "image": look.get("image"),
                }
            url_name = ("catalog:category", [slug])
            found.append(
                {
                    **look,
                    "key": slug,
                    "category": slug,
                    "url_name": url_name,
                    "all_url_name": url_name,
                    "groups": list(groups.items()),
                }
            )
        return found + [top for top in TOP_LINKS if not top["category"]]

    # ----- Products -----

    def items(self):
        if self._items is None:
            self._items = self._read_items()
        return list(self._items)

    def _read_items(self):
        variants = _active_variants(Q(product__is_active=True))
        found = defaultdict(set)
        products = Product.objects.in_shop().order_by(*FEATURED)
        products = list(products.values_list("pk", "slug", "category_id"))
        also_in = Product.also_in.through.objects.filter(product__is_active=True)
        links = [(pk, category) for pk, _slug, category in products]
        for product_id, category_id in [
            *links,
            *also_in.values_list("product_id", "category_id"),
        ]:
            if category_id in self._places:
                top, sub = self._places[category_id]
                found[product_id].add((top["slug"], sub["slug"]))
        prior = prior_prices()
        return [
            _item(pk, slug, variants[pk], found[pk], prior)
            for pk, slug, _category in products
            if pk in variants and pk in found
        ]

    def cards(self, items):
        ids = [item.pk for item in items]
        products = (
            Product.objects.select_related("material")
            .only("name", "size_text", "material__name")
            .in_bulk(ids)
        )
        pictures = defaultdict(list)
        for image in _pictures(product_id__in=ids):
            pictures[image.product_id].append(image)
        cards = []
        for item in items:
            product = products[item.pk]
            # The second one shows when a mouse is over the card.
            first, second, *_ = [*pictures[item.pk][:2], None, None]
            details = (product.material.name if product.material else "", product.size_text)
            cards.append(
                {
                    "name": product.name,
                    "url": reverse("catalog:product", args=[item.slug]),
                    "price": item.price,
                    "mrp": item.mrp,
                    "image": first and first.picture(product.name),
                    "image2": second and second.picture(product.name),
                    "detail": " · ".join(filter(None, details)),
                    "tag": item.tag,
                }
            )
        return cards

    # ----- The product page -----

    def _listed(self):
        """The products that the shop lists: items() as a query."""
        places = list(self._places)
        variants = ProductVariant.objects.filter(product=OuterRef("pk"), is_active=True)
        return Product.objects.in_shop().filter(_in_categories(places), Exists(variants))

    def _buyable(self):
        """Listed products with a variant that can be bought now."""
        variants = ProductVariant.objects.filter(
            Q(track_stock=False) | Q(stock_qty__gt=0), product=OuterRef("pk"), is_active=True
        )
        return self._listed().filter(Exists(variants))

    def _places_of(self, products) -> dict[int, tuple[dict, dict]]:
        """{product id: (top category, sub-category)}. When its main category is hidden: another
        one that lists it. Left out when there is none."""
        found = {p.pk: self._places.get(p.category_id) for p in products}
        if missing := [pk for pk, place in found.items() if place is None]:
            links = Product.also_in.through.objects.filter(product_id__in=missing)
            links = links.order_by("product_id", "category_id")
            for product_id, category_id in links.values_list("product_id", "category_id"):
                found[product_id] = found[product_id] or self._places.get(category_id)
        return {pk: place for pk, place in found.items() if place}

    def product_page(self, slug):
        """None unless the shop lists the product."""
        product = (
            Product.objects.in_shop().select_related("material", "colour").filter(slug=slug).first()
        )
        # MySQL ignores capitals and accents. An address has to match exactly.
        if product is None or product.slug != slug:
            return None
        place = self._places_of([product]).get(product.pk)
        rows = list(
            product.variants.filter(is_active=True)
            .select_related("colour")
            .order_by("sort_order", "pk")
        )
        if place is None or not rows:
            return None
        top, sub = place
        images = list(_pictures(product=product))
        page = ProductPage(
            product=_page_product(product, place),
            sku=product.sku,
            category_name=top["name"],
            sub_name=sub["name"],
            short_description=product.short_description,
            description=_lines(product.description),
            finish=product.finish,
            key_features=_lines(product.key_features),
            care=_lines(product.care_instructions),
            in_the_box=_lines(product.in_the_box),
            warranty=product.warranty,
            origin=product.country_of_origin,
            importer=product.importer,
            pictures=_gallery(product, images),
            option_label=_option_label(product, rows),
            variants=_page_variants(product, rows, images, list(product.dimensions.all())),
            returns_note=product.returns_note,
            seo_title=product.seo_title,
            seo_description=product.seo_description,
        )
        if product.family:
            page.family = list(
                self._listed()
                .filter(family=product.family)
                .select_related("colour")
                .only("name", "slug", "colour__name", "colour__hex")
                .order_by("pk")
            )
        return page

    def gallery(self, page):
        return page.pictures

    def family(self, page):
        return [
            {
                "name": product.name,
                "slug": product.slug,
                "colour": product.colour.name if product.colour else product.name,
                "hex": product.colour.hex if product.colour else "",
            }
            for product in page.family
        ]

    def _first(self, products, limit) -> list[tuple[dict, list[VariantRow]]]:
        """The cards of the first products of a query, each with its variants."""
        rows = list(products.values_list("pk", "slug")[:limit])
        if not rows:
            return []
        variants = _active_variants(Q(product__in=[pk for pk, _slug in rows]))
        prior = prior_prices()
        cards = self.cards([_item(pk, slug, variants[pk], set(), prior) for pk, slug in rows])
        return [(card, variants[pk]) for (pk, _slug), card in zip(rows, cards, strict=True)]

    def _rail(self, products, limit) -> list[dict]:
        """Cards with an icon button."""
        cards = []
        for card, variants in self._first(products, limit):
            if len(variants) > 1:
                card["choose_url"] = card["url"]
            else:
                card["add_sku"] = variants[0].sku
            cards.append(card)
        return cards

    def related(self, page):
        products = self._buyable().filter(_in_categories([page.product.sub_id]))
        return self._rail(products.exclude(pk=page.product.pk).order_by(*FEATURED), RELATED_LIMIT)

    def home_cards(self, limit) -> list[dict]:
        """The home page's "Featured furniture": the first products in Featured order that can be
        bought."""
        cards = []
        for card, variants in self._first(self._buyable().order_by(*FEATURED), limit):
            first = variants[0]
            card["status"] = "in_stock" if first.track_stock else "made_to_order"
            card["lead_days"] = first.lead_time_days
            cards.append(card)
        return cards

    # ----- The cart -----

    def variants(self, skus):
        wanted = set(skus)
        if not wanted:
            return {}
        in_cart = ProductVariant.objects.filter(
            product=OuterRef("pk"), is_active=True, sku__in=wanted
        )
        products = list(
            self._listed()
            .filter(Exists(in_cart))
            .select_related("material", "colour")
            .defer("description", "key_features", "care_instructions", "in_the_box", "warranty")
        )
        if not products:
            return {}
        rows, images = defaultdict(list), defaultdict(list)
        active = ProductVariant.objects.filter(product__in=products, is_active=True)
        for row in active.select_related("colour").order_by("sort_order", "pk"):
            rows[row.product_id].append(row)
        for image in _pictures(product__in=products):
            images[image.product_id].append(image)
        places = self._places_of(products)
        found = {}
        for product in products:
            if product.pk not in places or not rows[product.pk]:
                continue
            page = LinePage(
                product=_page_product(product, places[product.pk]),
                pictures=_gallery(product, images[product.pk]),
                option_label=_option_label(product, rows[product.pk]),
            )
            for variant in _page_variants(product, rows[product.pk], images[product.pk]):
                if variant.sku in wanted:  # exactly: MySQL ignores capitals
                    found[variant.sku] = (page, variant)
        return found

    def names(self, skus):
        rows = ProductVariant.objects.filter(sku__in=skus).values_list("sku", "product__name")
        return dict(rows)

    def picks(self, products, limit):
        found = self._buyable().order_by(*FEATURED)
        if products:
            subs = {(p.category, p.sub) for p in products}
            tops = {p.category for p in products}
            near, wider = [], []
            for pk, (top, sub) in self._places.items():
                if top["slug"] in tops:
                    wider.append(pk)
                    if (top["slug"], sub["slug"]) in subs:
                        near.append(pk)
            first = Case(When(_in_categories(near), then=0), default=1)
            found = (
                found.filter(_in_categories(wider))
                .exclude(slug__in=[p.slug for p in products])
                .order_by(first, *FEATURED)
            )
        return self._rail(found, limit)

    # ----- Search -----

    def search_version(self):
        return _search_version()

    def search_texts(self):
        names = {
            (top["slug"], sub["slug"]): (sub["name"], top["name"])
            for top, sub in self._places.values()
        }
        details = defaultdict(list)
        skus = defaultdict(list)
        for product_id, sku, *words in ProductVariant.objects.filter(
            is_active=True, product__is_active=True
        ).values_list("product_id", "sku", "size_label", "name", "colour__name"):
            skus[product_id].append(sku)
            details[product_id] += words
        products = {
            pk: (sku, name, words)
            for pk, sku, name, *words in Product.objects.in_shop().values_list(
                "pk", "sku", "name", "material__name", "colour__name", "finish", "size_text"
            )
        }
        return [
            SearchText(
                slug=item.slug,
                name=products[item.pk][1],
                types=sorted(names[place] for place in item.places),
                details=list(filter(None, [*products[item.pk][2], *details[item.pk]])),
                sku=products[item.pk][0],
                variant_skus=skus[item.pk],
            )
            for item in self.items()
            if item.pk in products
        ]
