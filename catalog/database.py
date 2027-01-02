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

from django.core.cache import cache
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.db.models.signals import m2m_changed, post_delete, post_save
from django.dispatch import receiver
from django.urls import reverse

from catalog.listing import PageTexts, Shop
from catalog.models import Category, Product, ProductImage, ProductVariant
from core.nav_sample import TOP_LINKS
from core.templatetags.money import percent_off

logger = logging.getLogger(__name__)

# ---------- Categories ----------

CACHE_KEY = "catalog:categories"
# Saving a category clears the cache. The timeout limits how long a change made another way waits.
CACHE_TIMEOUT = 300  # seconds
FIELDS = (
    "pk", "parent_id", "name", "slug", "intro", "menu_group", "menu_order", "sort_order",
    "seo_title", "seo_description",
)  # fmt: skip
# The fields of a product or variant that decide whether and where it is listed.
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


def _clear():
    try:
        cache.delete(CACHE_KEY)
    except Exception as error:  # noqa: BLE001
        logger.warning("Cache unavailable, categories not cleared: %s", type(error).__name__)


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


# ---------- Products ----------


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


def _tag(variants) -> str:
    """What the card says under the price. variants: (price, track_stock, stock_qty), the one
    shown first at the start."""
    if all(track_stock and not stock_qty for _price, track_stock, stock_qty in variants):
        return "Out of stock"
    return "" if variants[0][1] else "Made to order"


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
        self._items = None

    # ----- Categories -----

    def _top(self, slug):
        return next((top for top in self._tops if top["slug"] == slug), None)

    def category_names(self):
        return [(top["slug"], top["name"]) for top in self._tops]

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
        places = {
            sub["pk"]: (top["slug"], sub["slug"])
            for top in self._tops
            for sub in self._subs[top["pk"]]
        }
        variants = defaultdict(list)
        for product_id, *variant in (
            ProductVariant.objects.filter(is_active=True, product__is_active=True)
            .order_by("-is_default", "sort_order", "pk")
            .values_list("product_id", "price", "track_stock", "stock_qty")
        ):
            variants[product_id].append(variant)
        found = defaultdict(set)
        products = Product.objects.in_shop().order_by("-is_featured", "pk")
        products = list(products.values_list("pk", "slug", "category_id"))
        also_in = Product.also_in.through.objects.filter(product__is_active=True)
        links = [(pk, category) for pk, _slug, category in products]
        for product_id, category_id in [
            *links,
            *also_in.values_list("product_id", "category_id"),
        ]:
            if category_id in places:
                found[product_id].add(places[category_id])
        prior = prior_prices()
        return [
            Item(
                pk=pk,
                slug=slug,
                price=variants[pk][0][0],
                places=found[pk],
                tag=_tag(variants[pk]),
                mrp=prior.get(pk),
            )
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
        for image in ProductImage.objects.ready().filter(product_id__in=ids):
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
