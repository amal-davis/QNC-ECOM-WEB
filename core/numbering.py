"""Gap-free document numbers per Indian financial year (DATA_MODEL.md section 2, PRD ORD-06).

next_number("INV", date) returns "INV/26-27/00001". Call it inside the transaction that saves
the document. If that transaction rolls back, the number is given back too, so the series has
no gaps.
"""

import re
from datetime import date as Date
from datetime import datetime
from zoneinfo import ZoneInfo

from django.db import transaction

from core.models import NumberSequence

INDIA = ZoneInfo("Asia/Kolkata")
MAX_LENGTH = 16
PREFIX_PATTERN = re.compile(r"[A-Z]+")


class NumberingError(Exception):
    pass


def financial_year(day: Date) -> str:
    """The Indian financial year (1 April to 31 March) containing `day`, such as "26-27"."""
    start = day.year if day.month >= 4 else day.year - 1
    return f"{start % 100:02d}-{(start + 1) % 100:02d}"


def india_date(value: Date) -> Date:
    """The calendar date in India. A datetime must be timezone-aware and is converted first."""
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise NumberingError("next_number() needs a timezone-aware datetime, or a date.")
        return value.astimezone(INDIA).date()
    if isinstance(value, Date):
        return value
    raise NumberingError(f"next_number() needs a date or datetime, not {type(value).__name__}.")


def next_number(prefix: str, date: Date) -> str:
    if not isinstance(prefix, str) or not PREFIX_PATTERN.fullmatch(prefix):
        raise NumberingError(f"Prefix {prefix!r} must be capital letters only, such as 'INV'.")
    if not transaction.get_connection().in_atomic_block:
        raise NumberingError(
            "next_number() must run inside transaction.atomic(), in the same transaction "
            "that saves the document. Otherwise a rollback would leave a gap."
        )

    year = financial_year(india_date(date))
    key = f"{prefix}:{year}"

    # Make sure the row exists. This is INSERT ... ON DUPLICATE KEY UPDATE, which takes an
    # exclusive lock on the row in both cases, so two transactions creating the same new
    # sequence wait for each other instead of deadlocking.
    NumberSequence.objects.bulk_create(
        [NumberSequence(key=key, last_value=0)],
        update_conflicts=True,
        update_fields=["updated_at"],
    )
    sequence = NumberSequence.objects.select_for_update().get(key=key)

    value = sequence.last_value + 1
    number = f"{prefix}/{year}/{value:05d}"
    # Checked before saving, so a too-long number never uses up a value.
    if len(number) > MAX_LENGTH:
        raise NumberingError(
            f"{number!r} is longer than {MAX_LENGTH} characters, the GST limit for "
            "document numbers."
        )

    sequence.last_value = value
    sequence.save(update_fields=["last_value", "updated_at"])
    return number
