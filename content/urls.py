from django.urls import path

from content.views import home_interior, interior_room
from core.views import coming_soon

app_name = "content"

# Pages from PRD section 4 that are linked from the header or footer.
urlpatterns = [
    path("home-interior/", home_interior, name="home_interior"),
    path("home-interior/<slug:room>/", interior_room, name="home_interior_room"),
    path("about/", coming_soon, {"title": "About us"}, name="about"),
    path("careers/", coming_soon, {"title": "Careers"}, name="careers"),
    path("contact/", coming_soon, {"title": "Contact us"}, name="contact"),
    path("privacy-policy/", coming_soon, {"title": "Privacy policy"}, name="privacy_policy"),
    path("terms/", coming_soon, {"title": "Terms and conditions"}, name="terms"),
    path("refund-policy/", coming_soon, {"title": "Refund policy"}, name="refund_policy"),
    path("shipping-policy/", coming_soon, {"title": "Shipping policy"}, name="shipping_policy"),
]
