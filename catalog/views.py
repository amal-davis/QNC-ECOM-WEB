import json
from urllib.parse import quote

from django.conf import settings
from django.http import Http404, HttpResponseRedirect, QueryDict
from django.shortcuts import render
from django.urls import reverse
from django.utils.text import Truncator
from django.views.decorators.http import require_safe

from catalog import search as product_search
from catalog.listing import (
    ALL_DESCRIPTION,
    ALL_INTRO,
    ALL_NAME,
    LISTING_KEYS,
    SEARCH_SORTS,
    SORTS,
    PageTexts,
    get_shop,
)
from core.templatetags.money import inr, percent_off


@require_safe
def listing(request, slug=None, sub=None):
    """The shop listing (PRD page 6, docs/DESIGN.md "Shop listing"): /shop/, a category or
    a sub-category. Filters, sort and page are GET parameters. The
    products come from the sample catalogue or the database (catalog.listing.get_shop); an
    unknown category or sub-category is a 404."""
    shop = get_shop()
    texts = (
        shop.page_texts(slug, sub)
        if slug
        else PageTexts("", None, ALL_NAME, ALL_INTRO, ALL_DESCRIPTION)
    )
    if texts is None:
        raise Http404

    # The filter form sends to the category URL. Go on (302: a form result, not a moved
    # page, and never with the page number) when:
    # - exactly one product type is ticked: to its clean URL, /shop/steel/lockers/;
    # - the no-JavaScript price drop-downs sent price_min and price_max: to price=<min>-<max>.
    nothing_here = sub is not None and shop.is_empty(slug, sub)
    target = None if nothing_here else _form_redirect(shop, request, slug, sub)
    if target:
        return HttpResponseRedirect(target)

    # An empty sub-category has no filters, so its page is the same whatever the URL asks for.
    params = QueryDict() if nothing_here else request.GET
    result = shop.list_products(slug, None if nothing_here else sub, params)
    home = reverse("home")
    shop_url = reverse("catalog:shop")
    sub_name = texts.sub_name
    if slug is None:
        name = ALL_NAME
        crumbs = [{"label": "Home", "url": home}, {"label": ALL_NAME}]
        path = shop_url
    else:
        category_url = reverse("catalog:category", args=[slug])
        name = sub_name or texts.category_name
        crumbs = [{"label": "Home", "url": home}]
        if sub_name:
            crumbs += [{"label": texts.category_name, "url": category_url}, {"label": sub_name}]
        else:
            crumbs.append({"label": name})
        path = reverse("catalog:subcategory", args=[slug, sub]) if sub else category_url

    # SEO: the canonical URL leaves out filters and sort; a page number on its own is kept.
    # Any filter or sort makes the page noindex.
    page_number = result.page.number
    canonical = request.build_absolute_uri(path)
    if page_number > 1 and not any(request.GET.get(key) for key in LISTING_KEYS):
        canonical += f"?page={page_number}"
    # A shop with no products yet is not worth finding either.
    filtered = any(any(request.GET.getlist(key)) for key in LISTING_KEYS)
    noindex = not result.data or nothing_here or filtered
    breadcrumb_ld = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": number,
                "name": crumb["label"],
                "item": request.build_absolute_uri(crumb.get("url") or path),
            }
            for number, crumb in enumerate(crumbs, start=1)
        ],
    }
    types = [sub] if sub else shop.chosen_values(request.GET, slug)["type"]
    sort_links = [
        {
            "label": label,
            "url": shop.listing_url(
                slug, types, request.GET, sort=None if value == "featured" else value
            ),
            "current": value == result.sort,
        }
        for value, label in SORTS
    ]
    other_categories = [
        {"label": label, "url": reverse("catalog:category", args=[cat])}
        for cat, label in shop.category_names()
        if cat != slug
    ]
    return render(
        request,
        "catalog/listing.html",
        {
            "name": name,
            "intro": texts.intro,
            "description": texts.description,
            "crumbs": crumbs,
            "listing": result,
            "sorts": SORTS,
            "sort_links": sort_links,
            "sort_label": dict(SORTS)[result.sort],
            "path": path,
            "canonical": canonical,
            "noindex": noindex,
            # "<" escaped, so no value can close the <script> it sits in.
            "breadcrumb_json": json.dumps(breadcrumb_ld, ensure_ascii=False).replace(
                "<", "\\u003c"
            ),
            # The chosen filters, for the no-JavaScript sort form's hidden fields.
            "keep_filters": result.keep,
            "other_categories": other_categories,
            # A sub-category with no products yet.
            "nothing_here": nothing_here,
            "category_name": texts.category_name,
            "category_url": reverse("catalog:category", args=[slug]) if slug else "",
            "filter_data": result.data,
            "page_title": texts.title,
        },
    )


@require_safe
def search(request):
    """Search results (PRD page 8, docs/DESIGN.md section 8.14): /shop/search/?q=<words>, with
    the shop's filters, sort and pages.

    Never indexed, and the customer's words are never saved, nor in the page's title or meta
    tags. Every state is a normal page (200): results, an empty search, and nothing found."""
    shop = get_shop()
    query = product_search.clean(request.GET.get("q"))
    params, price_form = _price_from_form(request.GET)
    if price_form:
        types = shop.chosen_values(params)["type"]
        return HttpResponseRedirect(shop.search_url(query, types, params))
    # The page links repeat the query string, so they carry the cleaned search too.
    request.GET = params = params.copy()
    params["q"] = query

    context = {
        "crumbs": [{"label": "Home", "url": reverse("home")}, {"label": "Search"}],
        "search_query": query,  # for the search boxes, the header's too
        "search_shown": product_search.shown(query),
        "search_max": product_search.MAX_LENGTH,
        "categories": [
            {"label": label, "url": reverse("catalog:category", args=[slug])}
            for slug, label in shop.top_links()
        ],
    }
    found = product_search.search(query, shop) if query else None
    result = shop.list_products(params=params, search=found) if found and found.slugs else None
    if result and result.data:
        types = shop.chosen_values(params)["type"]
        context |= {
            "listing": result,
            "path": reverse("catalog:search"),
            "sorts": SEARCH_SORTS,
            "sort_label": dict(SEARCH_SORTS)[result.sort],
            "sort_links": [
                {
                    "label": label,
                    "url": shop.search_url(
                        query, types, params, sort=None if value == "featured" else value
                    ),
                    "current": value == result.sort,
                }
                for value, label in SEARCH_SORTS
            ],
            "keep_filters": result.keep,
            "filter_data": result.data,
        }
    elif query:
        context["single_words"] = [
            {"label": word, "count": count, "url": shop.search_url(word, [], QueryDict())}
            for word, count in product_search.single_words(query, shop)
        ]
    return render(request, "catalog/search.html", context)


def _price_from_form(params):
    """The no-JavaScript price drop-downs (price_min and price_max) as price=<min>-<max>:
    (params, whether they were sent)."""
    if "price_min" not in params and "price_max" not in params:
        return params, False
    params = params.copy()
    low = params.pop("price_min", [""])[-1]
    high = params.pop("price_max", [""])[-1]
    params.pop("price", None)
    if low or high:
        params["price"] = f"{low}-{high}"
    return params, True


def _form_redirect(shop, request, slug, sub):
    """Where the filter form's choices belong, or None to show this page."""
    params, price_form = _price_from_form(request.GET)
    if sub is not None:
        types = [sub]
    else:
        types = shop.chosen_values(params, slug)["type"]
    if price_form or (sub is None and len(types) == 1):
        return shop.listing_url(slug, types, params)
    return None


# ---------- The product page ----------

BRAND = "QNC Interior"
AVAILABILITY = {
    "in_stock": "https://schema.org/InStock",
    "made_to_order": "https://schema.org/MadeToOrder",
    "out_of_stock": "https://schema.org/OutOfStock",
}


def _json(data):
    """JSON for a <script> block: "<" escaped, so no value can close the script."""
    return json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")


def _cm(mm):
    """Millimetres as centimetres: 1680 -> "168", 455 -> "45.5"."""
    return f"{mm / 10:g}"


def _status(variant):
    if not variant.available:
        return "out_of_stock"
    return "made_to_order" if variant.made_to_order else "in_stock"


def _drawing(variant):
    """A simple line drawing of the product's box for the Dimensions section: the front
    face, the top and the right side in an oblique view, in a 320 x 230 SVG, with W, D and H
    measuring lines. Proportions follow the real sizes. None unless all three are known."""
    w, d, h = variant.width_mm, variant.depth_mm, variant.height_mm
    if not (w and d and h):
        return None
    # Room for the 16 px labels at the sides: "H 180 cm" and "D 45 cm", about 9 px a character.
    h_room = 9 * len(f"H {_cm(h)} cm") + 24
    d_room = 9 * len(f"D {_cm(d)} cm") + 16
    room = 320 - h_room - d_room
    scale = min(room / (w + 0.39 * d), 150 / (h + 0.225 * d))
    fw, fh = w * scale, max(h * scale, 6)
    ox, oy = 0.39 * d * scale, 0.225 * d * scale
    left = h_room + (room - fw - ox) / 2
    base = 190
    top = base - fh

    def pts(*points):
        return " ".join(f"{x:.1f},{y:.1f}" for x, y in points)

    return {
        "front": pts((left, top), (left + fw, top), (left + fw, base), (left, base)),
        "top": pts(
            (left, top), (left + ox, top - oy), (left + fw + ox, top - oy), (left + fw, top)
        ),
        "side": pts(
            (left + fw, top),
            (left + fw + ox, top - oy),
            (left + fw + ox, base - oy),
            (left + fw, base),
        ),
        "w_line": pts((left, base + 14), (left + fw, base + 14)),
        "w_text": (f"{left + fw / 2:.1f}", f"{base + 32:.1f}"),
        "h_line": pts((left - 14, top), (left - 14, base)),
        "h_text": (f"{left - 20:.1f}", f"{top + fh / 2 + 4:.1f}"),
        "d_line": pts((left + fw + 10, base), (left + fw + ox + 10, base - oy)),
        "d_text": (f"{left + fw + ox / 2 + 16:.1f}", f"{base - oy / 2 + 14:.1f}"),
        "w": _cm(w),
        "d": _cm(d),
        "h": _cm(h),
    }


def _variant_view(page, variant, url, whatsapp):
    """What the page shows for one variant, for the template and for product.js."""
    off = percent_off(variant.mrp, variant.price)
    sizes = [variant.width_mm, variant.depth_mm, variant.height_mm]
    size = " × ".join(_cm(mm) for mm in sizes) + " cm" if all(sizes) else ""
    size_line = " · ".join(filter(None, [page.product.material, size]))
    name = page.product.name + (f", {variant.label}" if variant.label else "")
    # Absolute, for JSON-LD and the WhatsApp message.
    link = f"{url}?variant={variant.sku}" if len(page.variants) > 1 else url
    return {
        "variant": variant,
        "sku": variant.sku,
        "label": variant.label,
        "status": _status(variant),
        "url": link,
        "size_line": size_line,
        "rows": [
            (label, _cm(mm))
            for label, mm in [
                *zip(("Width", "Depth", "Height"), sizes, strict=True),
                *variant.dimensions,
            ]
            if mm
        ],
        "drawing": _drawing(variant),
        "js": {
            "sku": variant.sku,
            "label": variant.label,
            "price": inr(variant.price),
            "mrp": inr(variant.mrp) if off else "",
            "off": f"{off}% off" if off else "",
            "status": _status(variant),
            "leadDays": variant.lead_time_days,
            "sizeLine": size_line,
            # Relative to the page, for history.replaceState (also on the Pages preview).
            "url": f"?variant={variant.sku}",
            "picture": variant.picture,  # None: the gallery stays as it is
            "whatsapp": f"{whatsapp}?text={quote(f'Hi, I am interested in {name}: {link}')}"
            if whatsapp
            else "",
        },
    }


def _shop_info(page, site, preview) -> dict:
    """What the Delivery, Returns and warranty and Product details sections show, from site
    settings and the product. Blank values are hidden. For a sample product (preview), "blank"
    lists them for each section, as a box marked for the client."""
    values = {
        "delivery": [
            ("Delivery and installation", site.delivery_info),
            ("Ways to pay", site.ways_to_pay),
        ],
        "returns": [
            ("Returns, refunds and exchange", site.returns_info),
            ("Cost of return shipping", site.return_shipping),
            ("This product's warranty", page.warranty),
        ],
        "details": [
            ("Country of origin", page.origin),
            ("Importer's name and address, if imported", page.importer),
        ],
    }
    blank = {
        key: [label for label, value in rows if not value]
        if preview and settings.SHOW_SAMPLE_CONTENT
        else []
        for key, rows in values.items()
    }
    return {
        "delivery_info": site.delivery_info,
        "ways_to_pay": site.ways_to_pay,
        "returns_info": site.returns_info,
        "return_shipping": site.return_shipping,
        "blank": blank,
    }


@require_safe
def product(request, slug):
    """The product page (PRD page 7, docs/DESIGN.md "Product page"): /product/<slug>/.
    A product that the shop doesn't list, or an unknown slug, is a 404. ?variant=<sku>
    picks a variant; an unknown or unavailable one shows the default (never an error). The
    canonical URL never has ?variant."""
    context = product_context(request, slug, request.GET.get("variant"))
    if context is None:
        raise Http404
    return render(request, "catalog/product.html", context)


def product_context(request, slug, variant_sku=None, shop=None):
    """Everything catalog/product.html shows, or None for an unknown slug. Also used by the
    /ui/ preview, which always shows a sample product."""
    shop = shop or get_shop()
    page = shop.product_page(slug)
    if page is None:
        return None
    item = page.product
    chosen = page.variant(variant_sku)
    path = reverse("catalog:product", args=[slug])
    canonical = request.build_absolute_uri(path)

    from core.models import SiteSettings

    site_settings = SiteSettings.load()
    whatsapp = site_settings.whatsapp_url
    variants = [_variant_view(page, v, canonical, whatsapp) for v in page.variants]
    current = next(v for v in variants if v["variant"] is chosen)

    pictures = shop.gallery(page)

    home = reverse("home")
    category_url = reverse("catalog:category", args=[item.category])
    sub_url = reverse("catalog:subcategory", args=[item.category, item.sub])
    crumbs = [
        {"label": "Home", "url": home},
        {"label": page.category_name, "url": category_url},
        {"label": page.sub_name, "url": sub_url},
        {"label": item.name},
    ]
    breadcrumb_ld = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": number,
                "name": crumb["label"],
                "item": request.build_absolute_uri(crumb.get("url") or path),
            }
            for number, crumb in enumerate(crumbs, start=1)
        ],
    }
    # Link previews and search engines get the JPG.
    images = [request.build_absolute_uri(p.get("preview") or p["url"]) for p in pictures]
    about = page.short_description or " ".join(page.description)
    # Only what we know: a blank value is left out. No aggregateRating or review, because there
    # are no real reviews. No brand for a real product, because we don't record who makes it.
    product_ld = {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": item.name,
        "image": images,
        "description": about,
        "sku": page.sku,
        "brand": {"@type": "Brand", "name": BRAND} if shop.preview else None,
        "offers": [
            {
                "@type": "Offer",
                "sku": v["sku"],
                "url": v["url"],
                "price": f"{v['variant'].price:.2f}",
                "priceCurrency": "INR",
                "availability": AVAILABILITY[v["status"]],
            }
            for v in variants
        ],
    }
    product_ld = {key: value for key, value in product_ld.items() if value}

    family = [
        {
            **other,
            "hex": other["hex"] or "#EEF1F4",
            "url": reverse("catalog:product", args=[other["slug"]]),
            "current": other["slug"] == slug,
        }
        for other in shop.family(page)
    ]

    return {
        "page": page,
        "item": item,
        "crumbs": crumbs,
        "pictures": pictures,
        # A link to a variant opens on its own photo.
        "first_picture": (chosen.picture or 0) if chosen.sku == variant_sku else 0,
        "variants": variants,
        "current": current,
        "has_sizes": any(v["rows"] for v in variants),
        "chosen": chosen,
        "family": family,
        "path": path,
        "canonical": canonical,
        "og_image": images[0] if images else "",
        "page_title": page.seo_title or item.name,
        "meta_description": page.seo_description
        or Truncator(about).chars(160)
        or f"{item.name}. {page.sub_name}, {page.category_name}.",
        "product_json": _json(product_ld),
        "breadcrumb_json": _json(breadcrumb_ld),
        "variant_data": [v["js"] for v in variants],
        "info": _shop_info(page, site_settings, shop.preview),
        "related": shop.related(page),
        "related_url": sub_url,
        "sub_name": page.sub_name,
        "quantity_max": 10,
    }
