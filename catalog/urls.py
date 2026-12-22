from django.urls import path
from django.views.generic import RedirectView

from catalog import views
from core.views import coming_soon

app_name = "catalog"

urlpatterns = [
    # The old showroom category URLs (PRD page 3) redirect for good to the shop listing:
    # one page per category, /shop/<category>/.
    path(
        "steel-furniture/",
        RedirectView.as_view(url="/shop/steel/", permanent=True, query_string=True),
    ),
    path(
        "wooden-furniture/",
        RedirectView.as_view(url="/shop/wooden/", permanent=True, query_string=True),
    ),
    path("sofas/", RedirectView.as_view(url="/shop/sofas/", permanent=True, query_string=True)),
    # Shop (pages 6 and 8). search/ must stay above <slug>/: "search" can never be a
    # category slug (DATA_MODEL.md section 4).
    path("shop/", views.listing, name="shop"),
    path("shop/search/", coming_soon, {"title": "Search results"}, name="search"),
    path("shop/<slug:slug>/", views.listing, name="category"),
    path("shop/<slug:slug>/<slug:sub>/", views.listing, name="subcategory"),
    # Product (page 7): outside the category path, so moving a product to another category
    # never breaks its link.
    path("product/<slug:slug>/", views.product, name="product"),
    # Offers (pages 9 and 10).
    path("offers/", coming_soon, {"title": "Offers"}, name="offers"),
    path("offers/<slug:slug>/", coming_soon, {"title": "Offer"}, name="offer"),
]
