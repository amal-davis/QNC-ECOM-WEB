from django.core.management.base import BaseCommand, CommandError

from catalog.management.commands.check_products import add_file_arguments, check_file
from catalog.models import ProductImage
from catalog.spreadsheet.save import save


class Command(BaseCommand):
    help = (
        "Checks a product spreadsheet as check_products does, and stops at any error. Then saves "
        "all of it or none of it. New products stay hidden until staff publish them."
    )

    def add_arguments(self, parser):
        add_file_arguments(parser)

    def handle(self, *args, **options):
        plan = check_file(self, options)
        if plan.waiting:
            rows = ", ".join(map(str, plan.waiting))
            raise CommandError(
                f"These rows have only a suggested category: {rows}. Add the category on the "
                "website, or choose one from the list. Nothing was saved."
            )
        save(plan)
        self.stdout.write(self.style.SUCCESS(f"\nSaved: {plan.count()}"))
        waiting = ProductImage.objects.exclude(status=ProductImage.Status.READY).count()
        if waiting:
            self.stdout.write(
                f"{waiting} pictures are being prepared. If that takes long, run "
                '"manage.py make_picture_sizes".'
            )
