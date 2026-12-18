import pytest
from django.contrib.auth import authenticate, get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.db.migrations.loader import MigrationLoader

User = get_user_model()
PASSWORD = "Teak-chair-4821"

pytestmark = pytest.mark.django_db


def test_create_user():
    user = User.objects.create_user("buyer@example.com", PASSWORD, first_name="Asha")
    user.refresh_from_db()
    assert user.check_password(PASSWORD)
    assert user.password != PASSWORD
    assert user.first_name == "Asha"
    assert user.phone == ""
    assert user.is_active
    assert not user.is_staff
    assert not user.is_superuser
    assert user.created_at and user.updated_at


def test_create_superuser():
    user = User.objects.create_superuser("owner@example.com", PASSWORD)
    assert user.is_staff
    assert user.is_superuser


def test_createsuperuser_command_needs_only_email_and_password(monkeypatch):
    monkeypatch.setenv("DJANGO_SUPERUSER_PASSWORD", PASSWORD)
    call_command("createsuperuser", email="Owner@Example.com", interactive=False, verbosity=0)
    assert User.objects.get().email == "owner@example.com"


@pytest.mark.parametrize("flag", ["is_staff", "is_superuser"])
def test_superuser_flags_cannot_be_turned_off(flag):
    with pytest.raises(ValueError, match="superuser"):
        User.objects.create_superuser("owner@example.com", PASSWORD, **{flag: False})


@pytest.mark.parametrize("email", ["", "   ", None])
def test_email_is_required(email):
    with pytest.raises(ValueError, match="email"):
        User.objects.create_user(email, PASSWORD)


def test_there_is_no_username():
    assert User.USERNAME_FIELD == "email"
    assert "username" not in {field.name for field in User._meta.get_fields()}


def test_email_is_trimmed_and_lower_cased_by_the_manager():
    user = User.objects.create_user("  Buyer@Example.COM ", PASSWORD)
    user.refresh_from_db()
    assert user.email == "buyer@example.com"


def test_email_is_trimmed_and_lower_cased_on_save():
    user = User.objects.create_user("buyer@example.com", PASSWORD)
    user.email = " New.Name@Example.COM "
    user.save()
    user.refresh_from_db()
    assert user.email == "new.name@example.com"


def test_duplicate_email_with_different_capitals_is_rejected():
    User.objects.create_user("buyer@example.com", PASSWORD)
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user("BUYER@Example.com", PASSWORD)
    with pytest.raises(ValidationError) as error:
        User(email="BUYER@Example.com", password="x").full_clean()
    assert "email" in error.value.message_dict
    assert User.objects.count() == 1


def test_database_itself_rejects_different_capitals():
    """bulk_create skips save(), so only the unique index and its collation are tested here."""
    User.objects.create_user("buyer@example.com", PASSWORD)
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.bulk_create([User(email="BUYER@EXAMPLE.COM", password="x")])


@pytest.mark.parametrize("email", ["buyer@example.com", "Buyer@Example.COM", " buyer@example.com "])
def test_login_by_email(client, email):
    user = User.objects.create_user("buyer@example.com", PASSWORD)
    assert authenticate(email=email, password=PASSWORD) == user
    assert client.login(username=email, password=PASSWORD)
    assert client.session["_auth_user_id"] == str(user.pk)


def test_login_fails_with_a_wrong_password_or_inactive_user(client):
    user = User.objects.create_user("buyer@example.com", PASSWORD)
    assert not client.login(username=user.email, password="wrong")
    user.is_active = False
    user.save()
    assert not client.login(username=user.email, password=PASSWORD)


def test_phone_may_be_shared_but_never_null():
    for name in ("one", "two"):
        User.objects.create_user(f"{name}@example.com", PASSWORD, phone="+919876543210")
    assert User.objects.filter(phone="+919876543210").count() == 2
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user("three@example.com", PASSWORD, phone=None)


def test_initial_migration_contains_only_user():
    migration = MigrationLoader(connection).get_migration("accounts", "0001_initial")
    assert [(type(op).__name__, op.name) for op in migration.operations] == [
        ("CreateModel", "User")
    ]
