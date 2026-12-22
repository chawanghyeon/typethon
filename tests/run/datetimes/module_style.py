import datetime
from dataclasses import dataclass


@dataclass
class Event:
    name: str
    start: datetime.datetime
    length: datetime.timedelta


def ends(e: Event) -> datetime.datetime:
    return e.start + e.length


def next_day(d: datetime.date) -> datetime.date:
    return d + datetime.timedelta(days=1)


def main() -> None:
    d = datetime.date(2024, 12, 31)
    print(next_day(d), datetime.datetime(2024, 1, 1, 12, 0).isoformat(), datetime.UTC, datetime.date.max)
    print(datetime.UTC, datetime.datetime.fromisoformat("2024-01-01T00:00:00+00:00"))
    e = Event("launch", datetime.datetime(2024, 5, 1, 9, 30), datetime.timedelta(hours=2, minutes=15))
    print(e, ends(e), [ends(e) > e.start], {e.start: e.name})
    zone = datetime.timezone(datetime.timedelta(hours=-5, minutes=-30))
    print(datetime.datetime(2024, 1, 1, tzinfo=zone), repr(zone), zone)


if __name__ == "__main__":
    main()
