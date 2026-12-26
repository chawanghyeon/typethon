from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from typing import TypeVar

T = TypeVar("T")
WIDE = 2**31
KEPT = -4611686018427387904
FAR = (1e15, -1e15, 1e18, 1e19, 253402300800.0)


def tried(act: Callable[[], T]) -> None:
    try:
        act()
        print("ran")
    except (OverflowError, ValueError, OSError) as e:
        print(type(e).__name__, e)


def stamps(at: float) -> None:
    tried(lambda: datetime.fromtimestamp(at, UTC))
    tried(lambda: date.fromtimestamp(at))
    tried(lambda: timedelta(seconds=at))


def main() -> None:
    day, now = date(2024, 2, 29), datetime(2024, 2, 29, 12, 30, tzinfo=UTC)
    tried(lambda: date(WIDE, 1, 1))
    tried(lambda: date(1, -WIDE - 1, 1))
    tried(lambda: datetime(1, 1, 1, WIDE))
    tried(lambda: time(0, 0, 0, 2**33))
    tried(lambda: time(0, fold=WIDE))
    tried(lambda: date.fromordinal(2**40))
    tried(lambda: datetime.fromordinal(2**40))
    tried(lambda: date.fromisocalendar(WIDE, 1, 1))
    tried(lambda: day.replace(year=KEPT))
    tried(lambda: now.replace(hour=KEPT))
    tried(lambda: now.replace(minute=WIDE))
    tried(lambda: time(1).replace(second=WIDE))
    tried(lambda: timedelta(days=WIDE))
    tried(lambda: timedelta(days=WIDE - 1))
    tried(lambda: timedelta(weeks=-WIDE))
    print(day.replace(day=1), now.replace(minute=0), now.replace(tzinfo=None), time(1).replace(second=9))
    for at in FAR:
        stamps(at)


if __name__ == "__main__":
    main()
