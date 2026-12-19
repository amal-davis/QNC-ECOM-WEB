from django.urls import path

from core.views import coming_soon

app_name = "cart"

urlpatterns = [
    path("cart/", coming_soon, {"title": "Cart"}, name="cart"),
]
