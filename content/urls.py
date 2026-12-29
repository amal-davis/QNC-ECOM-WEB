from django.urls import path

from content.views import contact, home_interior, interior_room, policy
from core.views import coming_soon

app_name = "content"

# Pages from PRD section 4 that are linked from the header or footer.
urlpatterns = [
    path("home-interior/", home_interior, name="home_interior"),
    path("home-interior/<slug:room>/", interior_room, name="home_interior_room"),
    path("about/", coming_soon, {"title": "About us"}, name="about"),
    path("careers/", coming_soon, {"title": "Careers"}, name="careers"),
    path("contact/", contact, name="contact"),
    path("privacy-policy/", policy, {"key": "privacy"}, name="privacy_policy"),
    path("terms/", policy, {"key": "terms"}, name="terms"),
    path("refund-policy/", policy, {"key": "refund"}, name="refund_policy"),
    path("shipping-policy/", policy, {"key": "shipping"}, name="shipping_policy"),
    path("warranty/", policy, {"key": "warranty"}, name="warranty"),
    path("dark-patterns-certificate/", policy, {"key": "dark_patterns"}, name="dark_patterns"),
]
