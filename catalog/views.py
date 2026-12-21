from django.http import Http404

from core.views import coming_soon

# The five top categories (PRD CAT-01). Until Category exists (phase S2), any other slug is a
# 404. Never use "search" or "p" as a slug: /shop/search/ and /shop/p/<slug>/ are taken.
SHOP_CATEGORIES = {
    "steel": "Steel furniture",
    "wooden": "Wooden furniture",
    "kids": "Kids furniture",
    "accessories": "Accessories",
    "sofas": "Sofas",
}


def category(request, slug):
    if slug not in SHOP_CATEGORIES:
        raise Http404
    return coming_soon(request, title=SHOP_CATEGORIES[slug])


def subcategory(request, slug, sub):
    """/shop/<category>/<sub-category>/. Until S2, only the sample menu's sub-categories
    (core.nav_sample) exist; any other pair is a 404."""
    from core.nav_sample import subcategories

    name = subcategories().get((slug, sub))
    if name is None:
        raise Http404
    return coming_soon(request, title=name)
