from django.urls import path

from core.views import coming_soon

app_name = "accounts"

# Linked from the header. The real pages come in phase S3; the login page must then support
# ?next= (INTEGRATION.md section 2).
urlpatterns = [
    path("accounts/login/", coming_soon, {"title": "Log in"}, name="login"),
    path("account/", coming_soon, {"title": "My account"}, name="account"),
]
