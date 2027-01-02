"""The sizes of a product photo, and where they are kept (DATA_MODEL.md section 4).

The original is private. From it, make() writes these files to the public storage:

    products/<image id>-<12 letters>/400.avif, 400.webp, ... 2000.webp, and 1200.jpg

The letters come from the original's content and RECIPE, so a new picture always has new names
and browsers can keep each file for a year (core.storage.PublicS3Storage).

ProductImage.save() calls start() once the picture is saved, which makes the sizes in a Celery
task. "manage.py make_picture_sizes" makes any that are missing.
"""

import hashlib
import logging

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import storages
from django.db import transaction

from core import pictures

logger = logging.getLogger(__name__)

FOLDER = "products/"  # in the public storage
# Width -> the most an AVIF may weigh, in kB, when quality allows. WebP gets 30% more.
SIZES = {400: 40, 800: 100, 1200: 180, 2000: 350}
ZOOM_WIDTH = 2000  # only the product page's zoom loads this one
PREVIEW_WIDTH = 1200  # the JPG, for link previews in WhatsApp and search engines
PREVIEW_KB = 280
# Change this when the sizes or the quality change, then run "make_picture_sizes --all".
RECIPE = "1"


def key_for(image_id: int, sha256: str) -> str:
    made_from = hashlib.sha256(f"{RECIPE}:{sha256}".encode()).hexdigest()
    return f"{image_id}-{made_from[:12]}"


def file_names(key: str, widths) -> dict[tuple[int, str], str]:
    """{(width, extension): name in the public storage}."""
    names = {(w, kind): f"{FOLDER}{key}/{w}.{kind}" for w in widths for kind in ("avif", "webp")}
    return names | {(PREVIEW_WIDTH, "jpg"): f"{FOLDER}{key}/{PREVIEW_WIDTH}.jpg"}


def url(key: str, width: int, extension: str) -> str:
    return storages["default"].url(f"{FOLDER}{key}/{width}.{extension}")


def delete_files(key: str, widths) -> None:
    """Remove a picture's public files. A storage problem is logged: it leaves a file nobody
    links to, and must never stop a save."""
    if not key:
        return
    for name in file_names(key, widths).values():
        try:
            storages["default"].delete(name)
        except Exception:  # noqa: BLE001 - any storage error
            logger.exception("Could not delete the picture file %s", name)


def make(image_id: int) -> bool:
    """Make the sizes of one picture. True when they are ready; False when the picture was
    deleted or replaced meanwhile. Safe to run twice."""
    from catalog.models import ProductImage

    image = ProductImage.objects.filter(pk=image_id).first()
    if image is None:
        return False
    with image.original.open("rb") as file:
        data = file.read()
    _checked, opened = pictures.read(data)
    picture = pictures.square(opened)
    widths = [width for width in SIZES if width <= picture.width]
    key = key_for(image_id, image.sha256)
    storage = storages["default"]
    for (width, extension), name in file_names(key, widths).items():
        if extension == "jpg":
            limit = PREVIEW_KB
        else:
            limit = SIZES[width] * (1.3 if extension == "webp" else 1)
        content = ContentFile(pictures.encode(picture, width, extension, limit))
        saved = storage.save(name, content)
        if saved != name:  # Already there, from an earlier run with the same content.
            storage.delete(saved)

    with transaction.atomic():
        row = ProductImage.objects.select_for_update().filter(pk=image_id).first()
        if row is None or row.sha256 != image.sha256:
            transaction.on_commit(lambda: delete_files(key, widths))
            return False
        old_key, old_widths = row.sizes_key, row.widths
        row.sizes_key, row.widths = key, widths
        row.status, row.problem = ProductImage.Status.READY, ""
        row.save(update_fields=["sizes_key", "widths", "status", "problem", "updated_at"])
        if old_key != key:
            transaction.on_commit(lambda: delete_files(old_key, old_widths))
    return True


def failed(image_id: int) -> None:
    """After the last try. Any earlier sizes stay on the website."""
    from catalog.models import ProductImage

    ProductImage.objects.filter(pk=image_id).update(
        status=ProductImage.Status.FAILED,
        problem="The sizes could not be made. Upload the picture again, or ask for help.",
    )


def broker_answers() -> bool:
    """Whether Celery's queue can be reached. Used only in development."""
    from config.celery import app

    if not settings.CELERY_BROKER_URL:
        return False
    try:
        with app.connection_for_write(connect_timeout=1) as connection:
            connection.ensure_connection(max_retries=1, interval_start=0, timeout=2)
    except Exception:  # noqa: BLE001 - each broker library has its own errors
        return False
    return True


def start(image_id: int) -> None:
    """Make the sizes soon, in a Celery worker. In development they are made now, unless
    CELERY_EAGER is False and the broker answers."""
    from catalog.tasks import make_picture_sizes

    if settings.DEBUG and not settings.CELERY_TASK_ALWAYS_EAGER and not broker_answers():
        try:
            make(image_id)
        except Exception:  # noqa: BLE001 - the same as the task's last try
            logger.exception("Could not make the sizes of picture %s", image_id)
            failed(image_id)
        return
    try:
        make_picture_sizes.delay(image_id)
    except Exception:  # noqa: BLE001 - the queue is down: the picture is saved and waits
        logger.exception("Picture %s waits: run manage.py make_picture_sizes", image_id)
