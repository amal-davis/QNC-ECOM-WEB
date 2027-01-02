import pytest
from django.contrib.auth.models import Permission
from django.test import RequestFactory
from django.urls import reverse

from accounts.models import User
from core.admin_navigation import navigation
from core.models import SiteSettings

PASSWORD = "a-Long-test-passw0rd"


@pytest.fixture
def superuser(db):
    return User.objects.create_superuser("owner@example.com", PASSWORD)


@pytest.fixture
def staff(db):
    """Staff with every permission, but not a superuser."""
    user = User.objects.create_user("staff@example.com", PASSWORD, is_staff=True)
    user.user_permissions.set(Permission.objects.all())
    return user


@pytest.fixture
def owner_client(client, superuser):
    client.force_login(superuser)
    return client


def sidebar(user):
    request = RequestFactory().get("/")
    request.user = user
    return {
        group["title"]: [item["title"] for item in group["items"]] for group in navigation(request)
    }


def test_admin_url_comes_from_settings(settings):
    assert reverse("admin:index") == "/" + settings.ADMIN_URL


@pytest.mark.django_db
def test_admin_login_works(client, superuser):
    login_url = reverse("admin:login")
    page = client.get(login_url)
    assert page.status_code == 200

    response = client.post(
        login_url,
        {"username": "owner@example.com", "password": PASSWORD, "next": reverse("admin:index")},
    )
    assert response.status_code == 302
    assert response.url == reverse("admin:index")
    assert client.get(reverse("admin:index")).status_code == 200


@pytest.mark.django_db
def test_admin_login_refuses_a_wrong_password(client, superuser):
    response = client.post(
        reverse("admin:login"), {"username": "owner@example.com", "password": "wrong"}
    )
    assert response.status_code == 200
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_admin_needs_login(client):
    response = client.get(reverse("admin:index"))
    assert response.status_code == 302
    assert response.url.startswith(reverse("admin:login"))


@pytest.mark.django_db
def test_sidebar_groups_for_a_superuser(superuser, owner_client, settings):
    settings.PLANNER_ENABLED = False
    groups = sidebar(superuser)
    assert list(groups) == ["Store", "Content", "Customers", "Settings"]
    assert groups["Store"] == ["Categories", "Colours", "Materials", "Products"]
    assert groups["Content"] == []  # No models yet, so Unfold hides it.
    assert groups["Customers"] == ["Users"]
    assert groups["Settings"] == [
        "Site settings",
        "Groups",
        "Clocked",
        "Crontabs",
        "Intervals",
        "Periodic tasks",
        "Solar events",
    ]
    html = owner_client.get(reverse("admin:index")).content.decode()
    for text in ["Customers", "Settings", "Site settings", "Periodic tasks"]:
        assert text in html
    # On a page with the sidebar only: the index also lists every app loaded when Django
    # started, which has the planner when the tests run with it on.
    html = owner_client.get(reverse("admin:accounts_user_changelist")).content.decode()
    assert "Site settings" in html and "Periodic tasks" in html
    assert "3D Planner" not in html


@pytest.mark.django_db
def test_groups_and_beat_tables_are_for_superusers_only(client, staff):
    groups = sidebar(staff)
    assert groups["Settings"] == ["Site settings"]
    assert groups["Customers"] == ["Users"]

    client.force_login(staff)
    for name in [
        "admin:auth_group_changelist",
        "admin:django_celery_beat_periodictask_changelist",
        "admin:django_celery_beat_crontabschedule_changelist",
        "admin:django_celery_beat_intervalschedule_changelist",
        "admin:django_celery_beat_solarschedule_changelist",
        "admin:django_celery_beat_clockedschedule_changelist",
    ]:
        assert client.get(reverse(name)).status_code == 403, name
    assert client.get(reverse("admin:accounts_user_changelist")).status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize(
    "name",
    [
        "admin:auth_group_add",
        "admin:django_celery_beat_periodictask_add",
        "admin:django_celery_beat_crontabschedule_add",
    ],
)
def test_superuser_pages_use_unfold(owner_client, name):
    response = owner_client.get(reverse(name))
    assert response.status_code == 200
    assert "unfold" in response.content.decode()


@pytest.mark.django_db
def test_site_settings_list_opens_the_single_row(owner_client):
    response = owner_client.get(reverse("admin:core_sitesettings_changelist"))
    assert response.status_code == 302
    assert response.url == reverse("admin:core_sitesettings_change", args=[1])
    assert owner_client.get(response.url).status_code == 200


@pytest.mark.django_db
def test_site_settings_cannot_be_added_or_deleted(owner_client):
    SiteSettings.load()
    assert owner_client.get(reverse("admin:core_sitesettings_add")).status_code == 403
    delete = reverse("admin:core_sitesettings_delete", args=[1])
    assert owner_client.get(delete).status_code == 403
    assert owner_client.post(delete, {"post": "yes"}).status_code == 403
    assert SiteSettings.objects.count() == 1


def settings_form(**changes):
    data = {
        "business_name": "Test Furniture",
        "legal_name": "Test Furniture Private Limited",
        "gstin": "",
        "address_line1": "1 Main Road",
        "address_line2": "",
        "city": "Kochi",
        "district": "Ernakulam",
        "pincode": "682001",
        "phone": "+914840000000",
        "whatsapp_number": "",
        "email": "shop@example.com",
        "google_maps_url": "",
        "map_embed_url": "",
        "office_address": "",
        "branches": "",
        "audit_date": "",
        "facebook_url": "",
        "instagram_url": "",
        "youtube_url": "",
        "order_alert_emails": "",
        "enquiry_alert_emails": "",
        "careers_alert_emails": "",
        "delivery_hsn_code": "",
        "delivery_code_type": "",
        "delivery_gst_rate": "",
    }
    return data | changes


def change_url():
    return reverse("admin:core_sitesettings_change", args=[SiteSettings.load().pk])


@pytest.mark.django_db
def test_alert_emails_are_edited_one_per_line(owner_client):
    response = owner_client.post(
        change_url(),
        settings_form(order_alert_emails="a@example.com\r\n\r\n  b@example.com  \r\n"),
    )
    assert response.status_code == 302
    assert SiteSettings.objects.get().order_alert_emails == ["a@example.com", "b@example.com"]

    page = owner_client.get(change_url()).content.decode()
    assert "a@example.com\nb@example.com</textarea>" in page


@pytest.mark.django_db
def test_invalid_alert_email_is_shown_next_to_the_field(owner_client):
    response = owner_client.post(
        change_url(), settings_form(order_alert_emails="a@example.com\nnot-an-email")
    )
    assert response.status_code == 200
    assert response.context["adminform"].form.errors["order_alert_emails"] == [
        "“not-an-email” is not a valid email address."
    ]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "changes, field, message",
    [
        ({"gstin": "29AABCT1234C1ZS"}, "gstin", "must be 32"),
        ({"gstin": "32AABCT1234C1Z6"}, "gstin", "last character doesn't match"),
        ({"delivery_hsn_code": "996511"}, "delivery_code_type", "all three"),
        (
            {
                "delivery_hsn_code": "996511",
                "delivery_code_type": "sac",
                "delivery_gst_rate": "0.18",
            },
            "delivery_gst_rate",
            "use 18, not 0.18",
        ),
    ],
)
def test_model_validation_errors_are_shown_next_to_the_field(owner_client, changes, field, message):
    response = owner_client.post(change_url(), settings_form(**changes))
    assert response.status_code == 200
    errors = response.context["adminform"].form.errors
    assert field in errors
    assert message in errors[field][0]
    assert message in response.content.decode().replace("&#x27;", "'")
    assert SiteSettings.objects.get().business_name == ""


@pytest.mark.django_db
def test_url_without_a_scheme_gets_https(owner_client):
    response = owner_client.post(change_url(), settings_form(instagram_url="instagram.com/test"))
    assert response.status_code == 302
    assert SiteSettings.objects.get().instagram_url == "https://instagram.com/test"


@pytest.mark.django_db
def test_user_admin_adds_and_edits_a_user_by_email(owner_client):
    add = owner_client.get(reverse("admin:accounts_user_add"))
    assert add.status_code == 200
    response = owner_client.post(
        reverse("admin:accounts_user_add"),
        {
            "email": "New.Buyer@Example.com",
            "phone": "+919400000001",
            "usable_password": "true",
            "password1": PASSWORD,
            "password2": PASSWORD,
        },
    )
    assert response.status_code == 302, response.context["adminform"].form.errors
    user = User.objects.get(email__iexact="new.buyer@example.com")
    assert user.check_password(PASSWORD)
    page = owner_client.get(reverse("admin:accounts_user_change", args=[user.pk]))
    assert page.status_code == 200
    assert "username" not in page.context["adminform"].form.fields
