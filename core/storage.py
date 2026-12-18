"""Private file storage for CVs, invoices and receipt vouchers (DATA_MODEL.md section 11).

A private storage never gives a public URL: url() raises PublicUrlNotAllowed. On the servers,
PrivateS3Storage.signed_url() gives a link that expires within 5 minutes. Call it only after
checking that the user may see the file.
"""

from django.core.files.storage import FileSystemStorage
from storages.backends.s3 import S3Storage

SIGNED_URL_SECONDS = 300


class PublicUrlNotAllowed(Exception):
    pass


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
