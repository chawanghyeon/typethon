from datetime import date, datetime
from uuid import UUID


def when(value: date | datetime | int) -> str:
    if isinstance(value, datetime):
        return "dt"
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def two(value: date | datetime | UUID | int) -> str:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, UUID):
        return "u"
    return str(value)


def main() -> None:
    print(when(date(2024, 1, 2)), when(3), when(datetime(2024, 1, 2, 3)))
    print(two(date(2024, 1, 2)), two(3), two(datetime(2024, 1, 2, 3)))


if __name__ == "__main__":
    main()
