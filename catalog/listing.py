"""The shop listing (filters, sorting and pages), and what the product page and search ask for.
The same for the sample catalogue and the database (docs/S2_PLAN.md section 5).

Shop does the work on a list of light items. catalog.sample.SampleShop and
catalog.database.DatabaseShop say which items there are, how they look on a card, and what the
categories are called. Ask get_shop() for the right one, once for each request.

An item has: slug; price; discount (a whole percent, or 0); added (higher is newer); and places,
its (category, sub-category) slugs: the main one and any "also in". items() is in Featured order.

Three filter groups: Price (a slider over PRICE_LADDER steps), Product type (the category's
sub-categories, or the categories on /shop/) and Discount. One product type has its own clean
URL (/shop/steel/lockers/); two or more stay on the category URL with type=<slug> repeated.
"""

import re
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

from django.conf import settings
from django.core.paginator import Paginator
from django.http import QueryDict
from django.urls import reverse

from catalog.product import LinePage, ProductPage, Variant
from core.templatetags.money import inr

PER_PAGE = 21  # 3 columns x 7 rows
RELATED_LIMIT = 8  # "You may also like"

ALL_NAME = "Shop all"
ALL_INTRO = "Sofas, steel and wooden furniture, kids furniture and accessories."
ALL_DESCRIPTION = (
    "Shop furniture online: sofas, steel furniture, wooden furniture, kids furniture and home "
    "accessories."
)


# Price steps in rupees, for the price slider and drop-downs. Each listing uses the run from
# the highest step at or below its cheapest product to the lowest step at or above its
# dearest (price_steps()). In the URL the price is price=<min>-<max>, both ends included,
# either end open (price=20000- or price=-50000); any whole number is accepted.
PRICE_LADDER = [
    0, 1000, 2000, 5000, 10000, 15000, 20000, 25000, 30000, 40000, 50000, 75000,
    100000, 150000, 200000, 300000, 500000,
]  # fmt: skip
PRICE_PATTERN = re.compile(r"(\d{0,9})-(\d{0,9})")
# Groups with more options than this show the first ones and "Show all (N)".
SHOW_FIRST = 6
# Discount options: (URL value, option label, chip label). "20% and above" is 20% or more.
DISCOUNTS = [
    ("10", "10% and above", "10% off and above"),
    ("20", "20% and above", "20% off and above"),
    ("30", "30% and above", "30% off and above"),
    ("40", "40% and above", "40% off and above"),
]
SORTS = [
    ("featured", "Featured"),
    ("price_asc", "Price low to high"),
    ("price_desc", "Price high to low"),
    ("newest", "Newest"),
]
# On the search page the first is by match, not the shop's own order. The URL has no sort for it.
SEARCH_SORTS = [("featured", "Best match"), *SORTS[1:]]
# The GET parameters that filter or sort. Any of them makes a page noindex.
# Other parameters (the old material, colour, size and availability) are ignored.
FILTER_KEYS = ("price", "type", "discount")
LISTING_KEYS = (*FILTER_KEYS, "sort")


@dataclass
class Listing:
    """Everything a listing page shows."""

    page: object  # A Django Page of card dicts.
    total: int  # Products matching the filters.
    groups: list = field(default_factory=list)  # Filter groups, see _groups().
    chosen: list = field(default_factory=list)  # [{label, group, url}]
    sort: str = "featured"
    is_filtered: bool = False
    filter_count: int = 0
    data: list = field(default_factory=list)  # For the phone panel's live count.
    form_action: str = "/shop/"  # The category URL: the filter form always sends there.
    clear_url: str = "/shop/"  # "Clear all": the category page, keeping the sort.
    keep: list = field(default_factory=list)  # (key, value) for the no-JavaScript sort form.
    query: str = ""  # The search, on the search page: the filter form sends it on.


def parse_price(value):
    """(low, high) from a price value such as "20000-50000", "20000-" or "-50000", with None
    for an open end. None when the value is not valid: not digits and a hyphen, both ends
    open, or the low end above the high end."""
    match = PRICE_PATTERN.fullmatch(value or "")
    if not match or not any(match.groups()):
        return None
    low, high = (int(part) if part else None for part in match.groups())
    if low is not None and high is not None and low > high:
        return None
    return low, high


def price_value(low, high):
    """The URL value for a price range: price_value(20000, None) is "20000-"."""
    if low is None and high is None:
        return ""
    return f"{'' if low is None else low}-{'' if high is None else high}"


def price_label(low, high):
    if low is None:
        return f"Up to {inr(high)}"
    if high is None:
        return f"From {inr(low)}"
    return f"{inr(low)} to {inr(high)}"


def price_steps(products):
    """The price steps for these products (see PRICE_LADDER): at least two."""
    prices = [p.price for p in products]
    if not prices:
        return PRICE_LADDER[:2]
    low = max((s for s in PRICE_LADDER if s <= min(prices)), default=0)
    high = min((s for s in PRICE_LADDER if s >= max(prices)), default=PRICE_LADDER[-1])
    steps = [s for s in PRICE_LADDER if low <= s <= high]
    if len(steps) < 2:
        following = [s for s in PRICE_LADDER if s > steps[0]]
        steps.append(following[0] if following else steps[0] + 1000)
    return steps


def _nearest(steps, value):
    """The index of the step nearest to value (the lower one on a tie)."""
    return min(range(len(steps)), key=lambda i: (abs(steps[i] - value), i))


def _price_group(steps_scope, chosen, url):
    """The price slider (static/js/price-slider.js): the steps for the products of the
    chosen types, and each range input's step number (0 to n-1) from the URL. A price that
    is not on a step is used exactly: its handle sits at the nearest step and the exact
    amount goes in data-exact-lo or data-exact-hi, so the label shows it and the URL keeps
    it until that handle is moved. The drop-downs are only for the no-JavaScript
    fallback."""
    steps = price_steps(steps_scope)
    last = len(steps) - 1
    low, high = parse_price(chosen["price"][0]) if chosen["price"] else (None, None)
    low_index = 0 if low is None else _nearest(steps, low)
    high_index = last if high is None else _nearest(steps, high)
    if low is not None and low_index == last:
        low_index = last - 1
    if high is not None and high_index == 0:
        high_index = 1
    if low_index >= high_index:  # The handles never meet or cross.
        if high is None or low_index < last:
            high_index = min(last, low_index + 1)
        low_index = high_index - 1

    def options(values, chosen_value, open_label, open_first):
        amounts = sorted(set(values) | ({chosen_value} if chosen_value is not None else set()))
        rows = [{"value": str(v), "label": inr(v), "selected": v == chosen_value} for v in amounts]
        blank = {"value": "", "label": open_label, "selected": chosen_value is None}
        return [blank, *rows] if open_first else [*rows, blank]

    return {
        "key": "price",
        "label": "Price",
        "kind": "price",
        "chosen": bool(chosen["price"]),
        "clear_url": url(price=None),
        "steps": steps,
        "low_index": low_index,
        "high_index": high_index,
        "last_index": last,
        # Only an amount from the URL that is not on its handle's step.
        "exact_low": low if low is not None and steps[low_index] != low else None,
        "exact_high": high if high is not None and steps[high_index] != high else None,
        # The amounts under the line and in aria-valuetext, as price-slider.js writes them.
        "low_label": inr(steps[low_index] if low is None else low),
        "high_label": inr(steps[high_index] if high is None else high),
        # Where the navy part starts and ends, as shares of the line (--ps-lo-n, --ps-hi-n).
        "low_share": f"{low_index / last:.4f}",
        "high_share": f"{high_index / last:.4f}",
        "min_options": options(steps[1:-1], low, "Min", open_first=True),
        "max_options": options(steps[1:-1], high, "Max", open_first=False),
        "value": chosen["price"][0] if chosen["price"] else "",
    }


def _option_group(key, label, kind, options, chosen, clear_url):
    for index, option in enumerate(options):
        option["extra"] = index >= SHOW_FIRST
    return {
        "key": key,
        "label": label,
        "kind": kind,  # "checkbox" or "radio"
        "options": options,
        "chosen": bool(chosen[key]),
        "clear_url": clear_url,
        "more": len(options) if len(options) > SHOW_FIRST else 0,
        "extra_checked": any(o["checked"] and o["extra"] for o in options),
    }


def _types(item, category) -> set[str]:
    """The item's product types at this level: its categories on /shop/, or its sub-categories
    in this category."""
    if category is None:
        return {cat for cat, _sub in item.places}
    return {sub for cat, sub in item.places if cat == category}


def _has_type(item, category, chosen) -> bool:
    return not _types(item, category).isdisjoint(chosen)


def _number(price):
    """A price for the page's JavaScript, with paise only if it has any."""
    return int(price) if price == int(price) else float(price)


@dataclass
class PageTexts:
    """The words of a category's or sub-category's page."""

    category_name: str
    sub_name: str | None
    title: str
    intro: str
    description: str


@dataclass
class SearchText:
    """One product's words, for catalog.search."""

    slug: str
    name: str
    types: list  # [(sub-category name, category name)], every place that lists it
    details: list  # material, colour, finish, size and the variants' names
    sku: str
    variant_skus: list


class Shop:
    """One source of products. The sources fill in the methods that are not written here."""

    # The sample catalogue shows boxes for what the client still has to fill in.
    preview = False

    def items(self) -> list:
        raise NotImplementedError

    def cards(self, items) -> list[dict]:
        """What components/product_card.html shows, one for each item, in the same order."""
        raise NotImplementedError

    def category_names(self) -> list[tuple[str, str]]:
        """The top categories in menu order: (slug, full name)."""
        raise NotImplementedError

    def sub_links(self, category) -> list[tuple[str, str]]:
        """A category's sub-categories in menu order: (slug, name). Not the empty ones
        (is_empty)."""
        raise NotImplementedError

    def page_texts(self, category, sub=None) -> PageTexts | None:
        """None when there is no such page."""
        raise NotImplementedError

    def top_links(self) -> list[tuple[str, str]]:
        """The top categories in menu order, with their short menu names."""
        raise NotImplementedError

    def product_page(self, slug) -> ProductPage | None:
        """Everything the product page needs, or None when there is no such product."""
        raise NotImplementedError

    def gallery(self, page) -> list[dict]:
        """Its pictures, for components/image.html. "zoom" in one is its largest file (url,
        width and height), when that is not the one that pages show."""
        raise NotImplementedError

    def family(self, page) -> list[dict]:
        """ "Also available in": name, slug, colour and hex, this product included, or []."""
        raise NotImplementedError

    def related(self, page) -> list[dict]:
        """Up to RELATED_LIMIT other products of its sub-category that can be bought, in Featured
        order, as cards with an icon button (add_sku or choose_url)."""
        raise NotImplementedError

    def variants(self, skus) -> dict[str, tuple[LinePage, Variant]]:
        """The products and variants for a cart's SKUs, in one go. Left out: unknown SKUs, and
        variants that the shop doesn't list. One that has sold out is there, with "available"
        False."""
        raise NotImplementedError

    def names(self, skus) -> dict[str, str]:
        """The product names for SKUs that variants() leaves out, as far as they are known."""
        return {}

    def picks(self, products, limit) -> list[dict]:
        """Cards as in related(), for "Picked for your cart": from the sub-categories of these
        products first, then from their categories, and none of the products themselves. With an
        empty cart: featured products."""
        raise NotImplementedError

    def search_texts(self) -> list[SearchText]:
        """Every product's words, in Featured order."""
        raise NotImplementedError

    def search_version(self):
        """Changes when search_texts() may have changed. None: don't keep the last ones."""
        raise NotImplementedError

    def is_empty(self, category, sub) -> bool:
        """Whether this sub-category has no products, so that its page says so and nothing links
        to it. The sample menu shows every one, as a preview."""
        return False

    def type_options(self, category):
        """Product type options at this level: (slug, name). A category's sub-categories, or the
        categories on /shop/."""
        return self.category_names() if category is None else self.sub_links(category)

    def chosen_values(self, params: QueryDict, category=None, sub=None) -> dict[str, list[str]]:
        """The valid values chosen in each group, without repeats. Price keeps the first valid
        value, written one way ("020000-" is "20000-"); discount keeps the first valid value.
        Product types follow the option order; on a sub-category URL the type is that
        sub-category, and any type parameter is ignored."""
        prices = [parse_price(v) for v in params.getlist("price")]
        first_price = next((limits for limits in prices if limits), None)
        discounts = [v for v in params.getlist("discount") if v in {d[0] for d in DISCOUNTS}]
        if sub is not None:
            types = [sub]
        else:
            wanted = set(params.getlist("type"))
            types = [slug for slug, _name in self.type_options(category) if slug in wanted]
        return {
            "price": [price_value(*first_price)] if first_price else [],
            "type": types,
            "discount": discounts[:1],
        }

    def _matches(self, product, chosen, category, skip=None):
        """Whether a product matches every chosen group except skip. Within a group values widen
        the results (OR); groups narrow them (AND)."""
        if skip != "price" and chosen["price"]:
            low, high = parse_price(chosen["price"][0])
            if (low is not None and product.price < low) or (
                high is not None and product.price > high
            ):
                return False
        if skip != "type" and chosen["type"] and not _has_type(product, category, chosen["type"]):
            return False
        if skip != "discount" and chosen["discount"]:
            if product.discount < int(chosen["discount"][0]):
                return False
        return True

    def listing_url(self, category, types, params, **changes):
        """The URL for a product type choice, keeping price, discount and sort (never the page
        or ignored parameters). One type: its clean URL (/shop/steel/lockers/, or /shop/sofas/
        from /shop/). None: the category page. Two or more: the category URL with type=<slug>
        repeated. changes replaces price, discount or sort (None drops it)."""
        if category is None:
            base = reverse("catalog:shop")
            if len(types) == 1:
                base, types = reverse("catalog:category", args=[types[0]]), []
        else:
            base = reverse("catalog:category", args=[category])
            if len(types) == 1:
                base, types = reverse("catalog:subcategory", args=[category, types[0]]), []
        return self._with_choices(base, types, params, category, changes)

    def search_url(self, query, types, params, **changes):
        """As listing_url, on the search page: always /shop/search/ with the search, however many
        types are chosen. types are categories."""
        return self._with_choices(reverse("catalog:search"), types, params, None, changes, query)

    def _with_choices(self, base, types, params, category, changes, search=""):
        query = QueryDict(mutable=True)
        if search:
            query["q"] = search
        if types:
            query.setlist("type", types)
        values = {"price": None, "discount": None, "sort": None}
        chosen = self.chosen_values(params, category)
        if chosen["price"]:
            values["price"] = chosen["price"][0]
        if chosen["discount"]:
            values["discount"] = chosen["discount"][0]
        if params.get("sort") in dict(SORTS) and params.get("sort") != "featured":
            values["sort"] = params.get("sort")
        values.update(changes)
        for key in ("price", "discount", "sort"):
            if values[key]:
                query[key] = values[key]
        encoded = query.urlencode()
        return base + (f"?{encoded}" if encoded else "")

    def _groups(self, scope, chosen, category, url):
        """The three filter groups: Price, Product type and Discount (hidden when nothing in
        the category has a discount of 10% or more). Counts in a group ignore that group's own
        choice: type counts follow price and discount, discount counts follow price and type."""
        steps_scope = [
            p for p in scope if not chosen["type"] or _has_type(p, category, chosen["type"])
        ]
        groups = [_price_group(steps_scope or scope, chosen, url)]

        others = [p for p in scope if self._matches(p, chosen, category, skip="type")]
        present = {slug for p in scope for slug in _types(p, category)}
        type_rows = [
            {
                "value": slug,
                "label": name,
                "count": sum(1 for p in others if slug in _types(p, category)),
                "checked": slug in chosen["type"],
            }
            for slug, name in self.type_options(category)
            if slug in present or slug in chosen["type"]
        ]
        if type_rows:
            groups.append(
                _option_group("type", "Product type", "checkbox", type_rows, chosen, url(types=[]))
            )

        others = [p for p in scope if self._matches(p, chosen, category, skip="discount")]
        discount_rows = []
        for value, label, _chip in DISCOUNTS:
            count = sum(1 for p in others if p.discount >= int(value))
            checked = value in chosen["discount"]
            if count or checked:
                discount_rows.append(
                    {"value": value, "label": label, "count": count, "checked": checked}
                )
        if any(p.discount >= int(DISCOUNTS[0][0]) for p in scope) and discount_rows:
            groups.append(
                _option_group(
                    "discount", "Discount", "radio", discount_rows, chosen, url(discount=None)
                )
            )
        return groups

    def list_products(self, category=None, sub=None, params=None, search=None) -> Listing:
        """Filter, sort and page the products of a category (all when None). On a
        sub-category URL, sub is the chosen product type. params is request.GET; unknown
        parameters and values are ignored. search is a catalog.search.Result: its products only,
        best match first, with every link staying on the search page."""
        params = params if params is not None else QueryDict()
        scope = self.items()
        if category is not None:
            scope = [p for p in scope if _types(p, category)]
        if search:
            by_slug = {p.slug: p for p in scope}
            # One may have been hidden since the search was indexed.
            scope = [by_slug[slug] for slug in search.slugs if slug in by_slug]
        chosen = self.chosen_values(params, category, sub)
        found = [p for p in scope if self._matches(p, chosen, category)]

        sort = params.get("sort", "featured")
        if sort not in dict(SORTS):
            sort = "featured"
        if sort == "price_asc":
            found.sort(key=lambda p: (p.price, p.added))
        elif sort == "price_desc":
            found.sort(key=lambda p: (-p.price, p.added))
        elif sort == "newest":
            found.sort(key=lambda p: -p.added)

        def url(types=None, **changes):
            types = chosen["type"] if types is None else types
            if search:
                return self.search_url(search.query, types, params, **changes)
            return self.listing_url(category, types, params, **changes)

        groups = self._groups(scope, chosen, category, url)

        chips = []
        names = dict(self.type_options(category))
        if chosen["price"]:
            label = price_label(*parse_price(chosen["price"][0]))
            chips.append({"label": label, "group": "Price", "url": url(price=None)})
        for slug in chosen["type"]:
            others = [t for t in chosen["type"] if t != slug]
            chips.append({"label": names[slug], "group": "Product type", "url": url(types=others)})
        if chosen["discount"]:
            chip = next(d[2] for d in DISCOUNTS if d[0] == chosen["discount"][0])
            chips.append({"label": chip, "group": "Discount", "url": url(discount=None)})

        keep = [("price", v) for v in chosen["price"]] + [
            ("discount", v) for v in chosen["discount"]
        ]
        if sub is None:
            keep = [("type", t) for t in chosen["type"]] + keep

        form_action = self.listing_url(category, [], QueryDict())
        clear_sort = sort if sort != "featured" else None
        clear_url = self.listing_url(category, [], QueryDict(), sort=clear_sort)
        if search:
            keep = [("q", search.query), *keep]
            form_action = reverse("catalog:search")
            clear_url = self.search_url(search.query, [], QueryDict(), sort=clear_sort)

        # Only this page's products become cards: the database reads their names and pictures here.
        page = Paginator(found, PER_PAGE).get_page(params.get("page"))
        shown = list(page.object_list)
        page.object_list = self.cards(shown)
        if search:  # A SKU typed in full opens that variant.
            for product, card in zip(shown, page.object_list, strict=True):
                if product.slug in search.skus:
                    card["url"] += f"?variant={search.skus[product.slug]}"
        return Listing(
            page=page,
            total=len(found),
            groups=groups,
            chosen=chips,
            sort=sort,
            is_filtered=bool(chips),
            filter_count=len(chips),
            data=[
                {
                    "price": _number(p.price),
                    "type": sorted(_types(p, category)),
                    "discount": p.discount,
                }
                for p in scope
            ],
            form_action=form_action,
            clear_url=clear_url,
            keep=keep,
            query=search.query if search else "",
        )


_shop = ContextVar("shop", default=None)


@contextmanager
def using(shop):
    """get_shop() gives this shop inside the block, whatever CATALOGUE_SOURCE is: /ui/ always
    shows the samples."""
    token = _shop.set(shop)
    try:
        yield
    finally:
        _shop.reset(token)


def get_shop() -> Shop:
    """The shop's products, from where CATALOGUE_SOURCE says."""
    if _shop.get():
        return _shop.get()
    if settings.CATALOGUE_SOURCE == "database":
        from catalog.database import DatabaseShop

        return DatabaseShop()
    from catalog.sample import SampleShop

    return SampleShop()
