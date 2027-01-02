import logging

from celery import shared_task

from catalog import product_pictures

logger = logging.getLogger(__name__)


# acks_late: a worker restarted in the middle, as in a deploy, starts the picture again.
@shared_task(bind=True, max_retries=3, acks_late=True)
def make_picture_sizes(self, image_id):
    """Make one product photo's sizes. Tries again after 30, 60 and 120 seconds, because the
    usual cause is the storage not answering."""
    try:
        product_pictures.make(image_id)
    except Exception as error:  # noqa: BLE001 - whatever went wrong, staff must see it
        if self.request.retries < self.max_retries:
            logger.warning("Picture %s: trying again (%s)", image_id, type(error).__name__)
            raise self.retry(exc=error, countdown=30 * 2**self.request.retries) from None
        logger.exception("Could not make the sizes of picture %s", image_id)
        product_pictures.failed(image_id)
