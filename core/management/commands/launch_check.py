from django.core.management.base import BaseCommand

from core import policies
from core.launch import report, warnings
from core.models import SiteSettings


class Command(BaseCommand):
    help = (
        "Lists every missing page, policy text, site setting, photo and placeholder before launch. "
        "It changes nothing. It exits with 1 while anything is left, apart from the warnings."
    )

    def handle(self, *args, **options):
        groups = report()
        total = 0
        for title, items in groups:
            total += len(items)
            self.stdout.write(self.style.MIGRATE_HEADING(f"\n{title} ({len(items)})"))
            for item in items:
                self.stdout.write(f"  [ ] {item}")
        for title, items in warnings():
            self.stdout.write(self.style.WARNING(f"\nCan come later: {title} ({len(items)})"))
            for item in items:
                self.stdout.write(f"  [!] {item}")
        site = SiteSettings.load()
        if any(policies.missing(policies.BY_KEY[key], site) for key in policies.CHECKOUT_NEEDS):
            self.stdout.write(
                "\nCheckout is closed until the Terms, Refund and Shipping policies are published."
            )
        if total:
            self.stdout.write(self.style.WARNING(f"\nNot ready: {total} items left."))
            raise SystemExit(1)
        self.stdout.write(self.style.SUCCESS("Ready."))
