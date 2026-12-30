import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone


@dataclass(frozen=True)
class Shift:
    name: str
    zone: timezone = dt.UTC
    first: date = field(default=date.min)
    gap: timedelta = timedelta.max
    kinds: tuple[date, date] = (date.min, date.max)


def stamped(text: str, zone: timezone = dt.UTC) -> str:
    return datetime.fromisoformat(text).replace(tzinfo=zone).isoformat()


def later(day: dt.date = dt.date.max, *, step: dt.timedelta = -dt.timedelta.resolution) -> str:
    return f"{day} {step}"


def read(text: str, reader: Callable[[str], date] = date.fromisoformat) -> date:
    return reader(text)


class Clock:
    def __init__(self, zone: timezone | None = dt.UTC) -> None:
        self.zone: timezone | None = zone

    def shown(self, end: date = date.max) -> str:
        return f"{self.zone} {end}"


def main() -> None:
    print(stamped("2024-01-02T03:04"), stamped("2024-01-02T03:04", timezone(timedelta(hours=9))))
    print(Shift("a"), Shift("b", gap=timedelta(1)).gap)
    print(later(), later(dt.date(2024, 1, 1)), Clock().shown(), Clock(None).shown(date.min))
    print(read("2024-02-03"))


if __name__ == "__main__":
    main()
