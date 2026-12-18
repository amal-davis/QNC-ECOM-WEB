from urllib.parse import parse_qs, urlparse

import pytest
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage, storages

from core.storage import PrivateFileSystemStorage, PrivateS3Storage, PublicUrlNotAllowed


def test_private_storage_refuses_a_public_url():
    private = storages["private"]
    assert isinstance(private, PrivateFileSystemStorage)
    with pytest.raises(PublicUrlNotAllowed):
        private.url("cvs/applicant.pdf")


def test_private_storage_saves_and_reads_files_outside_media(tmp_path):
    private = PrivateFileSystemStorage(location=tmp_path)
    name = private.save("invoices/INV-1.pdf", ContentFile(b"%PDF-test"))
    with private.open(name) as handle:
        assert handle.read() == b"%PDF-test"
    with pytest.raises(PublicUrlNotAllowed):
        private.url(name)


def test_private_folder_is_separate_from_public_media():
    assert settings.PRIVATE_MEDIA_ROOT != settings.MEDIA_ROOT
    assert settings.MEDIA_ROOT not in settings.PRIVATE_MEDIA_ROOT.parents
    assert storages["private"].location == str(settings.PRIVATE_MEDIA_ROOT)


def test_public_storage_gives_media_urls():
    assert default_storage.url("products/chair.webp") == "/media/products/chair.webp"


def make_s3(**options):
    return PrivateS3Storage(
        bucket_name="private-bucket",
        access_key="test-key",
        secret_key="test-secret",
        region_name="ap-south-1",
        **options,
    )


def test_private_s3_storage_refuses_a_public_url():
    with pytest.raises(PublicUrlNotAllowed):
        make_s3().url("invoices/INV-1.pdf")


def test_private_s3_storage_ignores_a_cdn_domain_and_unsigned_links():
    storage = make_s3(custom_domain="cdn.example.com", querystring_auth=False)
    url = storage.signed_url("invoices/INV-1.pdf")
    assert "cdn.example.com" not in url
    query = parse_qs(urlparse(url).query)
    assert query["X-Amz-Expires"] == ["300"]
    assert "X-Amz-Signature" in query


def test_signed_links_last_at_most_5_minutes():
    storage = make_s3()
    assert parse_qs(urlparse(storage.signed_url("a.pdf", expire=60)).query)["X-Amz-Expires"] == [
        "60"
    ]
    for expire in [0, 301, 3600]:
        with pytest.raises(ValueError, match="at most 300 seconds"):
            storage.signed_url("a.pdf", expire=expire)
