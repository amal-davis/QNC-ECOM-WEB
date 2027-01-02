from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from catalog.spreadsheet import workbook


class Command(BaseCommand):
    help = "Writes the blank product spreadsheet, with its guide and lists. Changes no products."

    def add_arguments(self, parser):
        parser.add_argument("file", help="Where to write it, such as QNC_product_template.xlsx.")
        parser.add_argument("--overwrite", action="store_true", help="Replace a file that exists.")

    def handle(self, *args, **options):
        path = new_file(options["file"], options["overwrite"])
        workbook.write(path)
        self.stdout.write(f"Written: {path}")


def new_file(name, overwrite) -> Path:
    path = Path(name)
    if path.suffix.lower() != ".xlsx":
        raise CommandError("The file's name must end in .xlsx.")
    if not path.parent.is_dir():
        raise CommandError(f"There is no folder {path.parent}.")
    if path.exists() and not overwrite:
        raise CommandError(f"{path} is already there. Use another name, or --overwrite.")
    return path
