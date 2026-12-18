import logging
import re
from decimal import Decimal

import pytest
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.test import override_settings

from core.models import SiteSettings, gstin_check_character, gstin_error

KERALA_GSTIN = "32AABCT1234C1Z5"


def filled(**changes):
    values = {
        "business_name": "Test Furniture",
        "legal_name": "Test Furniture Private Limited",
        "address_line1": "1 Main Road",
        "city": "Kochi",
        "district": "Ernakulam",
        "pincode": "682001",
        "phone": "+914840000000",
        "whatsapp_number": "+919400000000",
        "email": "shop@example.com",
        "map_embed_url": "https://maps.example.com/embed",
    }
    return SiteSettings(**(values | changes))


@pytest.fixture(autouse=True)
def seller_in_kerala(settings):
    settings.SELLER_STATE_CODE = "32"


def test_gstin_checksum_matches_the_published_example():
    assert gstin_check_character("27AAPFU0939F1Z") == "V"
    assert gstin_error("27AAPFU0939F1ZV") is None


@pytest.mark.django_db
def test_load_creates_the_single_row():
    assert not SiteSettings.objects.exists()
    settings_row = SiteSettings.load()
    assert settings_row.pk == 1
    assert settings_row.gstin == ""
    assert SiteSettings.objects.count() == 1


@pytest.mark.django_db
def test_saving_another_instance_updates_the_same_row():
    filled().save()
    filled(business_name="Renamed").save()
    assert SiteSettings.objects.count() == 1
    assert SiteSettings.objects.get().business_name == "Renamed"


@pytest.mark.django_db
def test_load_is_cached(django_assert_num_queries):
    SiteSettings.load()
    with django_assert_num_queries(0):
        assert SiteSettings.load().pk == 1


@pytest.mark.django_db
def test_cache_starts_empty_in_every_test():
    assert cache.get(SiteSettings.CACHE_KEY) is None


@pytest.mark.django_db
def test_save_clears_the_cache_after_commit(django_capture_on_commit_callbacks):
    filled().save()
    assert SiteSettings.load().business_name == "Test Furniture"

    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        filled(business_name="Renamed").save()
    # Not cleared until the transaction commits.
    assert SiteSettings.load().business_name == "Test Furniture"

    for callback in callbacks:
        callback()
    assert SiteSettings.load().business_name == "Renamed"


@pytest.mark.django_db
def test_gstin_may_be_blank():
    row = filled(gstin="")
    row.full_clean()
    row.save()


@pytest.mark.django_db
def test_valid_kerala_gstin_is_accepted():
    row = filled(gstin=KERALA_GSTIN)
    row.full_clean()
    row.save()
    assert SiteSettings.objects.get().gstin == KERALA_GSTIN


@pytest.mark.django_db
def test_gstin_from_another_state_is_rejected_on_save():
    karnataka = "29AABCT1234C1Z" + gstin_check_character("29AABCT1234C1Z")
    assert gstin_error(karnataka) is None
    with pytest.raises(ValidationError, match="must be 32"):
        filled(gstin=karnataka).save()
    assert not SiteSettings.objects.exists()


@pytest.mark.django_db
def test_gstin_follows_seller_state_code(settings):
    settings.SELLER_STATE_CODE = "29"
    karnataka = "29AABCT1234C1Z" + gstin_check_character("29AABCT1234C1Z")
    filled(gstin=karnataka).save()
    with pytest.raises(ValidationError, match="must be 29"):
        filled(gstin=KERALA_GSTIN).save()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "gstin",
    [
        "32aabct1234c1z5",  # lower case
        "32AABCT1234C1Z",  # too short
        "32AABCT1234C1Z55",  # too long
        "32AABC11234C1Z5",  # digit inside the PAN letters
        "32AABCT1234C0Z5",  # entity code 0
        "32AABCT1234C1Y5",  # 14th character must be Z
        "32AABCT1234C1Z6",  # wrong check character
        " 32AABCT1234C1Z5",
    ],
)
def test_invalid_gstin_is_rejected_on_save(gstin):
    with pytest.raises(ValidationError) as error:
        filled(gstin=gstin).save()
    assert "gstin" in error.value.message_dict
    assert not SiteSettings.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "code, code_type, rate, blank_fields",
    [
        ("9965", "", None, {"delivery_code_type", "delivery_gst_rate"}),
        ("", "sac", None, {"delivery_hsn_code", "delivery_gst_rate"}),
        ("", "", Decimal("18"), {"delivery_hsn_code", "delivery_code_type"}),
        ("996511", "sac", None, {"delivery_gst_rate"}),
    ],
)
def test_delivery_fields_are_all_filled_or_all_blank(code, code_type, rate, blank_fields):
    row = filled(delivery_hsn_code=code, delivery_code_type=code_type, delivery_gst_rate=rate)
    with pytest.raises(ValidationError) as error:
        row.save()
    assert set(error.value.message_dict) == blank_fields
    for field in blank_fields:
        assert "all three" in error.value.message_dict[field][0]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "code, code_type, rate, field, message",
    [
        ("9403", "sac", "18", "delivery_hsn_code", "must start with 99"),
        ("996511", "hsn", "18", "delivery_hsn_code", "must not start with 99"),
        ("99651", "sac", "18", "delivery_hsn_code", "4 or 6 digits"),
        ("996511", "sac", "0.18", "delivery_gst_rate", "use 18, not 0.18"),
        ("996511", "sac", "100.01", "delivery_gst_rate", "not be more than 100"),
        ("996511", "sac", "-1", "delivery_gst_rate", "must not be negative"),
    ],
)
def test_delivery_code_and_rate_are_checked(code, code_type, rate, field, message):
    row = filled(
        delivery_hsn_code=code, delivery_code_type=code_type, delivery_gst_rate=Decimal(rate)
    )
    with pytest.raises(ValidationError) as error:
        row.save()
    assert list(error.value.message_dict) == [field]
    assert message in error.value.message_dict[field][0]


@pytest.mark.django_db
def test_delivery_fields_may_be_all_blank_or_all_valid():
    filled().save()
    row = filled(
        delivery_hsn_code="996511", delivery_code_type="sac", delivery_gst_rate=Decimal("18.00")
    )
    row.full_clean()
    row.save()
    zero_rate = filled(
        delivery_hsn_code="996511", delivery_code_type="sac", delivery_gst_rate=Decimal("0")
    )
    zero_rate.full_clean()


@pytest.mark.django_db
def test_map_and_whatsapp_are_optional_and_map_url_may_be_long():
    long_url = "https://www.google.com/maps/embed?pb=" + "x" * 900
    row = filled(whatsapp_number="", map_embed_url=long_url)
    row.full_clean()
    row.save()
    assert SiteSettings.objects.get().map_embed_url == long_url
    filled(map_embed_url="").full_clean()


# Redis down: a port with nothing listening, and a password that must never be logged.
REDIS_DOWN = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": "redis://:s3cret-password@127.0.0.1:1/0",
        "OPTIONS": {"SOCKET_CONNECT_TIMEOUT": 0.5, "SOCKET_TIMEOUT": 0.5},
    }
}


@pytest.mark.django_db
def test_load_falls_back_to_the_database_when_redis_is_down(caplog):
    filled().save()
    with override_settings(CACHES=REDIS_DOWN), caplog.at_level(logging.WARNING, "core.models"):
        row = SiteSettings.load()
    assert row.business_name == "Test Furniture"
    assert "reading site settings from the database" in caplog.text
    assert re.search(r"(ConnectionError|TimeoutError): ", caplog.text)
    assert "s3cret" not in caplog.text


@pytest.mark.django_db
def test_save_works_when_redis_is_down(caplog, django_capture_on_commit_callbacks):
    with (
        override_settings(CACHES=REDIS_DOWN),
        caplog.at_level(logging.WARNING, "core.models"),
        django_capture_on_commit_callbacks(execute=True),
    ):
        filled(business_name="Saved while Redis was down").save()
    assert SiteSettings.objects.get().business_name == "Saved while Redis was down"
    assert "old site settings may show" in caplog.text
    assert "s3cret" not in caplog.text


@pytest.mark.django_db
@pytest.mark.parametrize("emails", [["not-an-email"], "shop@example.com", [1]])
def test_alert_emails_must_be_a_list_of_addresses(emails):
    with pytest.raises(ValidationError) as error:
        filled(order_alert_emails=emails).full_clean()
    assert "order_alert_emails" in error.value.message_dict


@pytest.mark.django_db
def test_alert_emails_accept_a_list():
    filled(order_alert_emails=["a@example.com", "b@example.com"]).full_clean()
