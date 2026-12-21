from django.urls import path

from catalog import views
from core.views import coming_soon

app_name = "catalog"

urlpatterns = [
    # Showroom pages (PRD section 4, page 3).
    path("steel-furniture/", coming_soon, {"title": "Steel furniture"}, name="steel_furniture"),
    path(
        "wooden-furniture/",
        coming_soon,
        {"title": "Wooden furniture"},
        name="wooden_furniture",
    ),
    path("sofas/", coming_soon, {"title": "Sofas"}, name="sofas"),
    # Shop (pages 6 and 8). search/ must stay above <slug>/: "search" and "p" can never be
    # category slugs (DATA_MODEL.md section 4).
    path("shop/", coming_soon, {"title": "Shop all"}, name="shop"),
    path("shop/search/", coming_soon, {"title": "Search results"}, name="search"),
    path("shop/p/<slug:slug>/", coming_soon, {"title": "Product"}, name="product"),
    path("shop/<slug:slug>/", views.category, name="category"),
    path("shop/<slug:slug>/<slug:sub>/", views.subcategory, name="subcategory"),
    # Offers (pages 9 and 10).
    path("offers/", coming_soon, {"title": "Offers"}, name="offers"),
    path("offers/<slug:slug>/", coming_soon, {"title": "Offer"}, name="offer"),
]
