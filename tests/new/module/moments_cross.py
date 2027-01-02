from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo


@dataclass
class Event:
    name: str
    at: datetime
    day: date


def later(at: datetime, by: timedelta = timedelta(hours=1)) -> datetime:
    return at + by


def parts(at: datetime) -> tuple[date, time, tzinfo | None, timedelta | None]:
    return at.date(), at.timetz(), at.tzinfo, at.utcoffset()


def spread(days: list[date]) -> dict[date, int]:
    return {day: day.day for day in days}


def kind(value: date | datetime | str) -> str:
    if isinstance(value, datetime):
        return "moment"
    if isinstance(value, date):
        return "day"
    return "text"


def zoned(at: datetime, zone: tzinfo) -> datetime:
    return at.astimezone(zone)


def event(name: str, at: datetime) -> Event:
    return Event(name, at, at.date())


def fixed(hours: int) -> timezone:
    return timezone(timedelta(hours=hours))


def place(name: str) -> ZoneInfo:
    return ZoneInfo(name)
