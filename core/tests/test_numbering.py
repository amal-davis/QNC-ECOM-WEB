import threading
from datetime import UTC, date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from django.db import close_old_connections, connection, transaction

from core.models import NumberSequence
from core.numbering import NumberingError, financial_year, next_number

INDIA = ZoneInfo("Asia/Kolkata")


def issue(prefix="INV", day=date(2026, 12, 18)):
    with transaction.atomic():
        return next_number(prefix, day)


@pytest.mark.parametrize(
    "day, year",
    [
        (date(2026, 4, 1), "26-27"),
        (date(2027, 3, 31), "26-27"),
        (date(2027, 4, 1), "27-28"),
        (date(2026, 1, 1), "25-26"),
        (date(2099, 4, 1), "99-00"),
    ],
)
def test_financial_year(day, year):
    assert financial_year(day) == year


@pytest.mark.django_db
def test_format_and_sequence():
    assert issue() == "INV/26-27/00001"
    assert issue() == "INV/26-27/00002"
    assert issue("RV") == "RV/26-27/00001"
    assert NumberSequence.objects.get(key="INV:26-27").last_value == 2


@pytest.mark.django_db
def test_numbers_restart_on_1_april():
    assert issue(day=date(2027, 3, 31)) == "INV/26-27/00001"
    assert issue(day=date(2027, 3, 31)) == "INV/26-27/00002"
    assert issue(day=date(2027, 4, 1)) == "INV/27-28/00001"
    # A late document dated in the old year continues the old series.
    assert issue(day=date(2027, 3, 31)) == "INV/26-27/00003"


@pytest.mark.django_db
def test_datetimes_use_the_date_in_india_not_utc():
    before = datetime(2027, 3, 31, 23, 30, tzinfo=INDIA)  # 18:00 UTC on 31 March
    after = datetime(2027, 4, 1, 0, 30, tzinfo=INDIA)  # 19:00 UTC on 31 March
    assert after.astimezone(UTC).date() == date(2027, 3, 31)

    assert issue(day=before) == "INV/26-27/00001"
    assert issue(day=after) == "INV/27-28/00001"
    # The same moments given in UTC or another zone are converted to India first.
    assert issue(day=before.astimezone(UTC)) == "INV/26-27/00002"
    assert issue(day=after.astimezone(UTC)) == "INV/27-28/00002"
    new_york = timezone(timedelta(hours=-4))
    assert issue(day=after.astimezone(new_york)) == "INV/27-28/00003"


@pytest.mark.django_db
def test_naive_datetime_is_rejected():
    with pytest.raises(NumberingError, match="timezone-aware"):
        issue(day=datetime(2027, 4, 1, 0, 30))


@pytest.mark.django_db
@pytest.mark.parametrize("day", ["2027-04-01", None, 20270401])
def test_date_must_be_a_date(day):
    with pytest.raises(NumberingError, match="date or datetime"):
        issue(day=day)


@pytest.mark.django_db
@pytest.mark.parametrize("prefix", ["", "inv", "IN/V", "INV:", "INV1", None])
def test_prefix_must_be_capital_letters(prefix):
    with pytest.raises(NumberingError, match="capital letters"):
        issue(prefix)


@pytest.mark.django_db
def test_number_longer_than_16_characters_is_rejected_and_uses_no_value():
    NumberSequence.objects.create(key="INV:26-27", last_value=999_999)
    with pytest.raises(NumberingError, match="longer than 16 characters"):
        issue()
    assert NumberSequence.objects.get(key="INV:26-27").last_value == 999_999

    with pytest.raises(NumberingError, match="longer than 16 characters"):
        issue("INVOICE")


@pytest.mark.django_db
def test_six_digit_numbers_still_fit():
    NumberSequence.objects.create(key="INV:26-27", last_value=99_999)
    assert issue() == "INV/26-27/100000"
    assert len("INV/26-27/100000") == 16


@pytest.mark.django_db(transaction=True)
def test_error_outside_a_transaction():
    with pytest.raises(NumberingError, match="inside transaction.atomic"):
        next_number("INV", date(2026, 12, 18))
    assert not NumberSequence.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_rollback_gives_the_number_back():
    assert issue() == "INV/26-27/00001"
    with pytest.raises(RuntimeError), transaction.atomic():
        assert next_number("INV", date(2026, 12, 18)) == "INV/26-27/00002"
        raise RuntimeError("saving the document failed")
    assert issue() == "INV/26-27/00002"


@pytest.mark.django_db(transaction=True)
def test_rollback_of_a_new_sequence_leaves_no_row():
    with pytest.raises(RuntimeError), transaction.atomic():
        next_number("RV", date(2026, 12, 18))
        raise RuntimeError("saving the document failed")
    assert not NumberSequence.objects.filter(key="RV:26-27").exists()
    assert issue("RV") == "RV/26-27/00001"


# Parallel transactions. Each thread has its own database connection.


def run_in_threads(*targets):
    errors = []

    def wrap(target):
        try:
            target()
        except Exception as error:  # noqa: BLE001 - reported by the test below
            errors.append(error)
        finally:
            close_old_connections()
            connection.close()

    threads = [threading.Thread(target=wrap, args=(t,)) for t in targets]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert not any(thread.is_alive() for thread in threads), "a thread is stuck"
    assert errors == []


def hold_lock_then_wait(numbers):
    """Thread A takes a number and holds its transaction open while thread B asks for one."""
    a_has_number = threading.Event()

    def a():
        with transaction.atomic():
            numbers.append(next_number("INV", date(2026, 12, 18)))
            a_has_number.set()
            # Thread B is now blocked on the row lock. Keep it waiting for a moment.
            threading.Event().wait(0.5)

    def b():
        assert a_has_number.wait(10)
        with transaction.atomic():
            numbers.append(next_number("INV", date(2026, 12, 18)))

    return a, b


def start_together(numbers, count):
    """Several threads ask for a number at the same moment."""
    barrier = threading.Barrier(count)

    def take():
        with transaction.atomic():
            barrier.wait(10)
            numbers.append(next_number("INV", date(2026, 12, 18)))
            threading.Event().wait(0.2)

    return [take] * count


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("row_exists", [True, False], ids=["row exists", "no row yet"])
def test_two_parallel_transactions_one_waits_for_the_other(row_exists):
    if row_exists:
        NumberSequence.objects.create(key="INV:26-27", last_value=7)
    first = 8 if row_exists else 1
    numbers = []
    run_in_threads(*hold_lock_then_wait(numbers))
    assert numbers == [f"INV/26-27/{first:05d}", f"INV/26-27/{first + 1:05d}"]
    assert NumberSequence.objects.get(key="INV:26-27").last_value == first + 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("row_exists", [True, False], ids=["row exists", "no row yet"])
@pytest.mark.parametrize("count", [2, 6])
def test_parallel_transactions_starting_together(row_exists, count):
    if row_exists:
        NumberSequence.objects.create(key="INV:26-27", last_value=7)
    first = 8 if row_exists else 1
    numbers = []
    run_in_threads(*start_together(numbers, count))
    assert sorted(numbers) == [f"INV/26-27/{n:05d}" for n in range(first, first + count)]
    assert NumberSequence.objects.filter(key="INV:26-27").count() == 1
