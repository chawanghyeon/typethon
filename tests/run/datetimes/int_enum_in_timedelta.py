from datetime import date, timedelta
from enum import IntEnum


class Days(IntEnum):
    SHORT = 3
    LONG = 14


def due(start: date, days: Days) -> date:
    return start + timedelta(days=days)


def main() -> None:
    print(due(date(2026, 1, 30), Days.LONG))
    print(timedelta(hours=Days.SHORT, days=Days.LONG, seconds=2.5))
    for d in Days:
        print(timedelta(d), date(2026, 1, d))


if __name__ == "__main__":
    main()
