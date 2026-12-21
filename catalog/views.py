import json

from django.http import Http404, HttpResponseRedirect
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_safe

from catalog import sample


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
