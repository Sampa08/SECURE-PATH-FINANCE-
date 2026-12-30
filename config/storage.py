"""
Private media storage backends for Secure Path Finance.

All borrower media (NRC front/back, selfie, collateral photos/videos) is
PRIVATE. Bytes must only ever be released by ``serve_private_media``, which
authorises the requesting user.

These backends therefore override ``url()`` so that a stored file always
resolves to the authenticated ``/media/<name>`` proxy route instead of a
direct, publicly reachable storage URL -- no matter where the bytes physically
live (local disk, a Zambia-hosted MinIO / S3-compatible bucket, or Cloudinary).
"""
from urllib.parse import quote

from django.conf import settings
from storages.backends.s3boto3 import S3Boto3Storage


class PrivateMediaURLMixin:
    """Route every media URL through the authenticated proxy view."""

    def url(self, name):
        if not name:
            return ""
        base = settings.MEDIA_URL
        if not base.endswith("/"):
            base += "/"
        return base + quote(name.lstrip("/"))


class PrivateMediaS3Storage(PrivateMediaURLMixin, S3Boto3Storage):
    """S3-compatible storage (MinIO, AWS, Wasabi, …) for private media.

    Works with a self-hosted MinIO instance exposed through a Cloudflare
    tunnel, or any S3-compatible provider. Objects stay private; the bucket
    is never given a public ACL.
    """

    default_acl = None
    querystring_auth = False
    file_overwrite = False
    object_parameters = {"CacheControl": "private, max-age=0, no-store"}


# Cloudinary is optional. Import it lazily so that S3 / filesystem deployments
# do not fail when Cloudinary is not configured.
try:
    from cloudinary_storage.storage import MediaCloudinaryStorage
except Exception:  # cloudinary_storage not installed or not configured
    MediaCloudinaryStorage = None


if MediaCloudinaryStorage is not None:

    class PrivateMediaCloudinaryStorage(PrivateMediaURLMixin, MediaCloudinaryStorage):
        """Cloudinary storage that still routes reads through the proxy view."""

        pass
