from django.core.management.base import BaseCommand, CommandError

from catalog.spreadsheet import check


class Command(BaseCommand):
    help = (
        "Checks a filled product spreadsheet: every problem with its row and column, and every "
        "change that an import would make. Saves nothing. Exits with 1 when there are errors."
    )

    def add_arguments(self, parser):
        add_file_arguments(parser)

    def handle(self, *args, **options):
        plan = check_file(self, options)
        self.stdout.write(f"\nNo errors: {plan.count()} Nothing was saved.")


def add_file_arguments(parser):
    parser.add_argument("file", help="The filled spreadsheet (.xlsx).")
    parser.add_argument("--pictures", metavar="FOLDER", help="The folder with the pictures.")
    parser.add_argument(
        "--with-stock",
        action="store_true",
        help="Also set the stock of variants that are in the shop already. Use it only with "
        "numbers counted today: an old file would undo sales.",
    )


def check_file(command, options) -> check.Plan:
    """Print what the check found. Stops with CommandError when there are errors."""
    plan = check.run(options["file"], options["pictures"], options["with_stock"])
    write, style = command.stdout.write, command.style
    for title, lines, colour in (
        ("Errors", plan.errors, style.ERROR),
        ("Warnings", plan.warnings, style.WARNING),
        ("Changes", [] if plan.errors else plan.changes, style.MIGRATE_HEADING),
    ):
        if lines:
            write(colour(f"\n{title} ({len(lines)})"))
            for line in lines:
                write(f"  {line}")
    if plan.errors:
        raise CommandError(f"{len(plan.errors)} errors. Nothing was saved.")
    if not plan.changes:
        write("\nNo changes.")
    return plan
