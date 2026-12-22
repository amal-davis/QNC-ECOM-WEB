from django.urls import path

from . import views

app_name = "accounts"

# PRD pages 15 to 18. LOGIN_URL is /accounts/login/; it keeps ?next= (INTEGRATION.md C11).
urlpatterns = [
    path("accounts/login/", views.LoginView.as_view(), name="login"),
    path("accounts/logout/", views.logout_view, name="logout"),
    path("accounts/register/", views.register, name="register"),
    path("accounts/password/reset/", views.ResetView.as_view(), name="password_reset"),
    path(
        "accounts/password/reset/sent/",
        views.ResetSentView.as_view(),
        name="password_reset_done",
    ),
    path(
        "accounts/password/reset/done/",
        views.ResetDoneView.as_view(),
        name="password_reset_complete",
    ),
    path(
        "accounts/password/reset/<uidb64>/<token>/",
        views.ResetConfirmView.as_view(),
        name="password_reset_confirm",
    ),
    path("account/", views.account, name="account"),
]
