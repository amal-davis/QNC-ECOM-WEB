"""File storage (DATA_MODEL.md section 11): the public bucket for product, banner and room
files and 3D models, and private storage for CVs, invoices and receipt vouchers.

A private storage never gives a public URL: url() raises PublicUrlNotAllowed. On the servers,
PrivateS3Storage.signed_url() gives a link that expires within 5 minutes. Call it only after
checking that the user may see the file.
"""

from pathlib import PurePosixPath

from django.conf import settings as django_settings
from django.core.files.storage import FileSystemStorage
from storages.backends.s3 import S3Storage

SIGNED_URL_SECONDS = 300


class PublicUrlNotAllowed(Exception):
    pass


class PublicS3Storage(S3Storage):
    """Staging and production: the public bucket."""

    def get_object_parameters(self, name):
        """3D models always get their own content type. Without this, S3Storage uses the type
        the browser sent with the upload, which is often application/octet-stream."""
        params = super().get_object_parameters(name)
        extension = PurePosixPath(name).suffix.lower()
        content_type = django_settings.MODEL_CONTENT_TYPES.get(extension)
        return {**params, "ContentType": content_type} if content_type else params


class PrivateStorageMixin:
    def url(self, name, *args, **kwargs):
        raise PublicUrlNotAllowed(
            f"{type(self).__name__} has no public URLs. Check the user's permission, then use "
            "signed_url() on the servers, or a download view."
        )


class PrivateFileSystemStorage(PrivateStorageMixin, FileSystemStorage):
    """Local development. The folder (PRIVATE_MEDIA_ROOT) is never served."""


class PrivateS3Storage(PrivateStorageMixin, S3Storage):
    """Staging and production: a private bucket with no CDN."""

    def __init__(self, **settings):
        super().__init__(**settings)
        # Whatever the options say, never use a public domain or unsigned links.
        self.custom_domain = None
        self.cloudfront_signer = None
        self.querystring_auth = True

    def signed_url(self, name, expire=SIGNED_URL_SECONDS):
        if not 0 < expire <= SIGNED_URL_SECONDS:
            raise ValueError(f"A signed link may last at most {SIGNED_URL_SECONDS} seconds.")
        return S3Storage.url(self, name, expire=expire)
