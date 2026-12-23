import mimetypes
from urllib.parse import parse_qs, urlparse

import pytest
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage, storages
from django.core.files.uploadedfile import SimpleUploadedFile

from core.storage import (
    PrivateFileSystemStorage,
    PrivateS3Storage,
    PublicS3Storage,
    PublicUrlNotAllowed,
)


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


# ---------- 3D model content types ----------

MODELS = [
    ("planner/models/a.glb", "model/gltf-binary"),
    ("planner/models/A.GLB", "model/gltf-binary"),
    ("planner/models/a.usdz", "model/vnd.usdz+zip"),
]


@pytest.mark.parametrize(("name", "content_type"), MODELS)
def test_model_types_are_registered(name, content_type):
    assert mimetypes.guess_type(name) == (content_type, None)


@pytest.mark.parametrize("sent", ["application/octet-stream", "", "text/plain"])
@pytest.mark.parametrize(("name", "content_type"), MODELS)
def test_the_public_bucket_ignores_the_browsers_type_for_models(name, content_type, sent):
    storage = PublicS3Storage(bucket_name="public-bucket", object_parameters={"CacheControl": "x"})
    upload = SimpleUploadedFile("a.glb", b"glTF", content_type=sent)
    params = storage._get_write_parameters(name, upload)
    assert params["ContentType"] == content_type
    assert params["CacheControl"] == "x"  # other options are kept


def test_the_public_bucket_leaves_other_files_alone():
    storage = PublicS3Storage(bucket_name="public-bucket")
    upload = SimpleUploadedFile("a.jpg", b"jpeg", content_type="image/jpeg")
    assert storage._get_write_parameters("products/a.jpg", upload)["ContentType"] == "image/jpeg"
