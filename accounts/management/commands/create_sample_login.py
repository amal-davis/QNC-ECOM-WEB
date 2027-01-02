"""python manage.py create_sample_login: a customer to try the signed-in pages with, such as the
order history, on your own computer. Development only. Nothing runs it automatically: not a
migration, a fixture or the deploy script."""

import os
import secrets

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

EMAIL = "order.history@example.com"
DEVELOPMENT = ("config.settings.dev", "config.settings.test")


def refusal() -> str:
    """Why this site must not have a sample login, or ""."""
    module = os.environ.get("DJANGO_SETTINGS_MODULE", "")
    if module not in DEVELOPMENT:
        return f"these are not the development settings ({module or 'none set'})"
    if not settings.DEBUG:
        return "DEBUG is False"
    if not settings.SHOW_SAMPLE_CONTENT:
        return "SHOW_SAMPLE_CONTENT is False"
    return ""


class Command(BaseCommand):
    help = (
        f"Development only: makes the sample customer {EMAIL} with a new random password, and "
        "prints it. Run it again for another password. It refuses on staging and production."
    )

    def handle(self, *args, **options):
        reason = refusal()
        if reason:
            raise CommandError(
                f"Refused: the sample login is for development only, and {reason}. "
                "Nothing was changed."
            )
        User = get_user_model()
        password = secrets.token_urlsafe(12)
        user = User.objects.filter(email=EMAIL).first() or User(email=EMAIL)
        if user.is_staff or user.is_superuser:
            raise CommandError(f"Refused: {EMAIL} is a staff account. Nothing was changed.")
        user.first_name = user.first_name or "Asha Menon"
        user.phone = user.phone or "+919876543210"
        user.set_password(password)
        user.save()
        self.stdout.write(f"Email:    {EMAIL}\nPassword: {password}")
