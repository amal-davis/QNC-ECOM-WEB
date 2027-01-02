from django.core.management.base import BaseCommand

from catalog.management.commands.product_template import new_file
from catalog.spreadsheet import export, workbook


class Command(BaseCommand):
    help = "Writes the products now in the shop as a product spreadsheet, which can be imported."

    def add_arguments(self, parser):
        parser.add_argument("file", help="Where to write it, such as products.xlsx.")
        parser.add_argument("--overwrite", action="store_true", help="Replace a file that exists.")

    def handle(self, *args, **options):
        path = new_file(options["file"], options["overwrite"])
        rows, empty = export.rows()
        workbook.write(path, rows)
        self.stdout.write(f"Written: {path} ({len(rows)} variants)")
        if empty:
            self.stdout.write(f"Left out, because they have no variant: {', '.join(empty)}")
