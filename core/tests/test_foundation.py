import pytest
from django.apps import apps
from django.conf import settings
from django.core.management import call_command
from django.db import DataError, connection, transaction


def fetch_one(sql, params=None):
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchone()


@pytest.mark.django_db
def test_database_is_mysql_8_4():
    assert connection.vendor == "mysql"
    assert not connection.mysql_is_mariadb
    assert connection.mysql_version[:2] == (8, 4)


@pytest.mark.django_db
def test_database_and_connection_use_the_agreed_collation():
    expected = ("utf8mb4", "utf8mb4_0900_ai_ci")
    assert fetch_one("SELECT @@character_set_database, @@collation_database") == expected
    assert fetch_one("SELECT @@character_set_connection, @@collation_connection") == expected


@pytest.mark.django_db
def test_user_table_uses_innodb_and_the_agreed_collation():
    row = fetch_one(
        "SELECT ENGINE, TABLE_COLLATION FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s",
        ["accounts_user"],
    )
    assert row == ("InnoDB", "utf8mb4_0900_ai_ci")


@pytest.mark.django_db
def test_strict_mode_rejects_values_that_are_too_long():
    assert "STRICT_TRANS_TABLES" in fetch_one("SELECT @@sql_mode")[0].split(",")
    with pytest.raises(DataError), transaction.atomic():
        apps.get_model("accounts", "User").objects.create_user("a@example.com", phone="9" * 16)


@pytest.mark.django_db
def test_no_migrations_are_missing():
    call_command("makemigrations", check=True, dry_run=True, verbosity=0)


def test_time_zone():
    assert settings.TIME_ZONE == "Asia/Kolkata"
    assert settings.USE_TZ is True


def test_every_store_app_is_registered_with_only_the_models_built_so_far():
    labels = "accounts core catalog cart orders payments content notifications".split()
    models = {
        label: sorted(m.__name__ for m in apps.get_app_config(label).get_models())
        for label in labels
    }
    assert models.pop("accounts") == ["User"]
    assert models.pop("core") == ["NumberSequence", "SiteSettings"]
    assert models.pop("catalog") == [  # S2 milestone 1 (docs/S2_PLAN.md)
        "Category",
        "Colour",
        "Material",
        "PriceHistory",
        "Product",
        "ProductDimension",
        "ProductImage",
        "ProductVariant",
        "SkuRegistry",
    ]
    assert not any(models.values())
