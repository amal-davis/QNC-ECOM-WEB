"""python manage.py make_picture_sizes: makes the sizes of product photos that are still waiting
or failed, now, without Celery. Safe to run at any time."""

from django.core.management.base import BaseCommand, CommandError

from catalog import product_pictures
from catalog.models import ProductImage


class Command(BaseCommand):
    help = "Makes the sizes of product photos that are waiting or failed."

    def add_arguments(self, parser):
        parser.add_argument(
            "--all", action="store_true", help="Every photo, after the sizes or quality changed."
        )

    def handle(self, *args, **options):
        images = ProductImage.objects.order_by("pk")
        if not options["all"]:
            images = images.exclude(status=ProductImage.Status.READY)
        done, problems = 0, []
        for pk in list(images.values_list("pk", flat=True)):
            try:
                done += product_pictures.make(pk)
            except Exception as error:  # noqa: BLE001 - go on with the others
                product_pictures.failed(pk)
                problems.append(f"Picture {pk}: {type(error).__name__}: {error}")
        self.stdout.write(f"{done} made, {len(problems)} failed.")
        if problems:
            raise CommandError("\n".join(problems))
