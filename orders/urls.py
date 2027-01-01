from django.urls import path

from orders import views

app_name = "orders"

urlpatterns = [
    # PRD page 12. S3 adds /checkout/pay/<order-uuid>/ and /checkout/result/<order-uuid>/.
    path("checkout/", views.checkout, name="checkout"),
    path("checkout/pay/", views.pay, name="pay"),  # sample payment, S1 only
    path("order/<uuid:order_id>/", views.order, name="order"),
    path("accounts/orders/", views.history, name="history"),
    path("track/", views.track, name="track"),
]
