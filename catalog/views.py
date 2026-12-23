import json
import logging
from urllib.parse import quote

from django.conf import settings
from django.http import Http404, HttpResponseRedirect
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_safe

from catalog import sample
from core.home_sample import picture
from core.templatetags.money import inr, percent_off

logger = logging.getLogger(__name__)


@require_safe
def listing(request, slug=None, sub=None):
    """The shop listing (PRD page 6, docs/DESIGN.md "Shop listing"): /shop/, a category or
    a sub-category. Filters, sort and page are GET parameters. Until S2 the products come
    from catalog.sample; an unknown category or sub-category is a 404."""
    if slug is not None and slug not in sample.CATEGORIES:
        raise Http404
    sub_name = None
    if sub is not None:
        sub_name = dict(sample.sub_links(slug)).get(sub)
        if sub_name is None:
            raise Http404

    # The filter form sends to the category URL. Go on (302: a form result, not a moved
    # page, and never with the page number) when:
    # - exactly one product type is ticked: to its clean URL, /shop/steel/lockers/;
    # - the no-JavaScript price drop-downs sent price_min and price_max: to price=<min>-<max>.
    target = _form_redirect(request, slug, sub)
    if target:
        return HttpResponseRedirect(target)

    result = sample.list_products(slug, sub, request.GET)
    home = reverse("home")
    shop_url = reverse("catalog:shop")
    if slug is None:
        name, intro, description = sample.ALL_NAME, sample.ALL_INTRO, sample.ALL_DESCRIPTION
        crumbs = [{"label": "Home", "url": home}, {"label": "Shop all"}]
        path = shop_url
    else:
        category_name, intro, description = sample.CATEGORIES[slug]
        category_url = reverse("catalog:category", args=[slug])
        name = sub_name or category_name
        crumbs = [{"label": "Home", "url": home}, {"label": category_name, "url": category_url}]
        if sub_name:
            crumbs.append({"label": sub_name})
            description = f"{sub_name}: {description}"
        else:
            crumbs[-1] = {"label": category_name}
        path = reverse("catalog:subcategory", args=[slug, sub]) if sub else category_url

    # SEO: the canonical URL leaves out filters and sort; a page number on its own is kept.
    # Any filter or sort makes the page noindex.
    page_number = result.page.number
    canonical = request.build_absolute_uri(path)
    if page_number > 1 and not any(request.GET.get(key) for key in sample.LISTING_KEYS):
        canonical += f"?page={page_number}"
    noindex = any(any(request.GET.getlist(key)) for key in sample.LISTING_KEYS)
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
    types = [sub] if sub else sample.chosen_values(request.GET, slug)["type"]
    sort_links = [
        {
            "label": label,
            "url": sample.listing_url(
                slug, types, request.GET, sort=None if value == "featured" else value
            ),
            "current": value == result.sort,
        }
        for value, label in sample.SORTS
    ]
    other_categories = [
        {"label": label, "url": reverse("catalog:category", args=[cat])}
        for cat, label in sample.top_links()
        if cat != slug
    ]
    return render(
        request,
        "catalog/listing.html",
        {
            "name": name,
            "intro": intro,
            "description": description,
            "crumbs": crumbs,
            "listing": result,
            "sorts": sample.SORTS,
            "sort_links": sort_links,
            "sort_label": dict(sample.SORTS)[result.sort],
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
            "filter_data": result.data,
            "page_title": name
            if sub_name is None
            else f"{sub_name} | {sample.CATEGORIES[slug][0]}",
        },
    )


def _form_redirect(request, slug, sub):
    """Where the filter form's choices belong, or None to show this page."""
    params = request.GET
    price_form = "price_min" in params or "price_max" in params
    if price_form:
        params = params.copy()
        low = params.pop("price_min", [""])[-1]
        high = params.pop("price_max", [""])[-1]
        params.pop("price", None)
        if low or high:
            params["price"] = f"{low}-{high}"
    if sub is not None:
        types = [sub]
    else:
        types = sample.chosen_values(params, slug)["type"]
    if price_form or (sub is None and len(types) == 1):
        return sample.listing_url(slug, types, params)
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
    measuring lines. Proportions follow the real sizes."""
    w, d, h = variant.width_mm, variant.depth_mm, variant.height_mm
    scale = min(210 / (w + 0.39 * d), 150 / (h + 0.225 * d))
    fw, fh = w * scale, max(h * scale, 6)
    ox, oy = 0.39 * d * scale, 0.225 * d * scale
    left = 60 + (210 - fw - ox) / 2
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
        "w_text": (f"{left + fw / 2:.1f}", f"{base + 30:.1f}"),
        "h_line": pts((left - 14, top), (left - 14, base)),
        "h_text": (f"{left - 20:.1f}", f"{top + fh / 2 + 4:.1f}"),
        "d_line": pts((left + fw + 10, base), (left + fw + ox + 10, base - oy)),
        "d_text": (f"{left + fw + ox / 2 + 16:.1f}", f"{base - oy / 2 + 14:.1f}"),
        "w": _cm(w),
        "d": _cm(d),
        "h": _cm(h),
    }


def _model_urls(page) -> dict[str, str]:
    """The 3D model's URL by variant SKU, for "View in 3D" (PRD CAT-09, INTEGRATION.md section
    9): the variant's own model, else the product's. Variants without one are left out.

    Empty while the planner is off, which never imports it. If the planner fails, the error is
    logged and the page shows without the button."""
    if not settings.PLANNER_ENABLED:
        return {}
    try:
        from planner.services import get_model_url

        product_url = get_model_url(page.sku)
        urls = {v.sku: get_model_url(v.sku) or product_url for v in page.variants}
    except Exception:
        logger.exception("No 3D view for product %s: get_model_url failed.", page.sku)
        return {}
    return {sku: url for sku, url in urls.items() if url}


def _variant_view(page, variant, url, whatsapp, model_url=""):
    """What the page shows for one variant, for the template and for product.js."""
    off = percent_off(variant.mrp, variant.price)
    size_line = (
        f"{page.product.material} · {_cm(variant.width_mm)} × {_cm(variant.depth_mm)} × "
        f"{_cm(variant.height_mm)} cm"
    )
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
            ("Width", _cm(variant.width_mm)),
            ("Depth", _cm(variant.depth_mm)),
            ("Height", _cm(variant.height_mm)),
            *((label, _cm(mm)) for label, mm in variant.dimensions),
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
            "whatsapp": f"{whatsapp}?text={quote(f'Hi, I am interested in {name}: {link}')}"
            if whatsapp
            else "",
            **({"model": model_url} if model_url else {}),
        },
    }


@require_safe
def product(request, slug):
    """The product page (PRD page 7, docs/DESIGN.md "Product page"): /product/<slug>/.
    Until S2 the product comes from catalog.sample; an unknown slug is a 404. ?variant=<sku>
    picks a variant; an unknown or unavailable one shows the default (never an error). The
    canonical URL never has ?variant."""
    context = product_context(request, slug, request.GET.get("variant"))
    if context is None:
        raise Http404
    return render(request, "catalog/product.html", context)


def product_context(request, slug, variant_sku=None):
    """Everything catalog/product.html shows, or None for an unknown slug. Also used by the
    /ui/ preview."""
    page = sample.product_page(slug)
    if page is None:
        return None
    item = page.product
    chosen = page.variant(variant_sku)
    path = sample.product_url(slug)
    canonical = request.build_absolute_uri(path)

    from core.models import SiteSettings

    site_settings = SiteSettings.load()
    whatsapp = site_settings.whatsapp_url
    models = _model_urls(page)
    variants = [
        _variant_view(page, v, canonical, whatsapp, models.get(v.sku, "")) for v in page.variants
    ]
    current = next(v for v in variants if v["variant"] is chosen)

    pictures = []
    for number, name in enumerate(page.pictures, start=1):
        alt = item.name if number == 1 else f"{item.name}, picture {number}"
        pictures.append(picture(name, alt))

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
    images = [request.build_absolute_uri(p["url"]) for p in pictures]
    # No aggregateRating or review: there are no real reviews.
    product_ld = {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": item.name,
        "image": images,
        "description": page.short_description,
        "sku": page.sku,
        "brand": {"@type": "Brand", "name": BRAND},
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

    # Delivery and installation: SiteSettings.delivery_info (an S2 field). Until it is
    # filled in, a placeholder marked for the client, only while SHOW_SAMPLE_CONTENT is True;
    # otherwise the section is hidden.
    delivery_info = getattr(site_settings, "delivery_info", "")
    show_delivery = bool(delivery_info) or settings.SHOW_SAMPLE_CONTENT

    family = [
        {
            "name": p.name,
            "colour": p.colour,
            "hex": sample.COLOUR_HEX.get(p.colour, "#EEF1F4"),
            "url": sample.product_url(p.slug),
            "current": p.slug == slug,
        }
        for p in page.family
    ]

    return {
        "page": page,
        "item": item,
        "crumbs": crumbs,
        "pictures": pictures,
        "variants": variants,
        "current": current,
        "chosen": chosen,
        "family": family,
        "path": path,
        "canonical": canonical,
        "og_image": images[0],
        "meta_description": page.short_description,
        "product_json": _json(product_ld),
        "breadcrumb_json": _json(breadcrumb_ld),
        "variant_data": [v["js"] for v in variants],
        "has_models": bool(models),
        "delivery_info": delivery_info,
        "show_delivery": show_delivery,
        "related": sample.related_products(item),
        "related_url": sub_url,
        "sub_name": page.sub_name,
        "quantity_max": 10,
    }
