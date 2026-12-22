from django.urls import path

from cart import views
from core.views import coming_soon

app_name = "cart"

urlpatterns = [
    path("cart/", views.cart, name="cart"),
    path("cart/add/", views.add, name="add"),
    # PRD page 12, built in S3. The cart's Checkout button goes here.
    path("checkout/", coming_soon, {"title": "Checkout"}, name="checkout"),
]
