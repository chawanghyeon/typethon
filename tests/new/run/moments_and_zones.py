import datetime as dt
import random
from datetime import UTC, date, datetime, time, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

When = date | datetime
PLACES = ["America/New_York", "Europe/London", "Asia/Seoul", "Australia/Lord_Howe", "Africa/Casablanca", "UTC"]


def zone() -> tzinfo | None:
    pick = random.randrange(4)
    if pick == 0:
        return None
    if pick == 1:
        return timezone(timedelta(seconds=random.randrange(-86399, 86400)))
    return ZoneInfo(random.choice(PLACES))


def moment() -> datetime:
    start = datetime(1900, 1, 1) + timedelta(
        days=random.randrange(70000), seconds=random.randrange(86400), microseconds=random.randrange(1000000)
    )
    return start.replace(tzinfo=zone(), fold=random.randrange(2))


def told(when: datetime) -> None:
    print(repr(when), when, when.utcoffset(), when.dst(), when.tzname())
    print(when.strftime("%a %A %b %B %d %H %I %j %m %M %p %S %U %w %W %x %X %y %Y %Z %z %f %% %G %V %u %c"))
    print(when.date(), when.timetz(), when.isocalendar(), when.ctime(), when.timetuple().tm_yday)
    print(datetime.fromisoformat(when.isoformat()) == when, when.isoformat(" ", "minutes"))
    other = zone()
    if when.tzinfo is not None and other is not None:
        there = when.astimezone(other)
        print(there, there == when, there - when, there.timestamp() == when.timestamp(), when.timestamp())


def around_changes() -> None:
    place = ZoneInfo("America/New_York")
    for day in (datetime(2024, 3, 10), datetime(2024, 11, 3), datetime(2090, 11, 5)):
        for minutes in range(0, 240, 30):
            for fold in (0, 1):
                wall = (day + timedelta(minutes=minutes)).replace(tzinfo=place, fold=fold)
                print(wall, wall.tzname(), wall.astimezone(UTC), wall.astimezone(UTC).astimezone(place).fold)


def spans() -> None:
    a = timedelta(random.randrange(-9999, 9999), random.randrange(-(10**9), 10**9), random.randrange(-(10**9), 10**9))
    b = timedelta(hours=random.uniform(-1000, 1000), minutes=random.uniform(-1e5, 1e5))
    n, f = random.randrange(1, 1000), random.uniform(0.5, 9.5)
    print(repr(a), a, b, a + b, a - b, -a, abs(b), a * n, a // n, a / n, a * f, a / f)
    print(repr(a / b), a // b, a % b, divmod(a, b), a.total_seconds(), a < b, a == b)


def wrong() -> None:
    texts = ["2024-02-30", "2024-1-01", "", "2024-W54-1"]
    for text in texts:
        try:
            print(date.fromisoformat(text))
        except ValueError:
            print("no date", repr(text))
    for year, month, day in ((0, 1, 1), (2023, 2, 29), (2024, 13, 1)):
        try:
            print(datetime(year, month, day))
        except ValueError:
            print("out of range", year, month, day)
    for shown, form in (("2024-05", "%Y-%m-%d"), ("1 Foo", "%d %b")):
        try:
            print(datetime.strptime(shown, form))
        except ValueError as error:
            print(error)
    try:
        print(date.max + timedelta(days=1))
    except OverflowError as error:
        print(error)
    try:
        print(datetime(2024, 1, 1) < datetime(2024, 1, 1, tzinfo=UTC))
    except TypeError as error:
        print(error)
    try:
        ZoneInfo("No/Where")
    except ZoneInfoNotFoundError as error:
        print(type(error).__name__, error)


def kind(value: When) -> str:
    return f"moment {value:%H}" if isinstance(value, datetime) else f"day {value:%d}"


def main() -> None:
    random.seed(11)
    for _ in range(60):
        told(moment())
        spans()
    around_changes()
    wrong()
    day = date(2024, 2, 29)
    print(kind(day), kind(datetime(2024, 1, 1, 5)), day - date(2024, 1, 1), day + timedelta(days=366))
    print(datetime.combine(day, time(1, 2), tzinfo=UTC), dt.datetime.fromisoformat("2024-05-06T07:08:09Z"))
    print(dt.date.max, dt.time(23, 59, fold=1), sorted({day, date(2020, 1, 1)}), {day: 1}[date(2024, 2, 29)])
    print(datetime.strptime("06/May/2024:07:08:09 +0900", "%d/%b/%Y:%H:%M:%S %z"), len(available_timezones()) > 400)
    print(date.fromisocalendar(2020, 53, 7), day.replace(year=2028), time.min, timedelta.resolution, day.weekday())


if __name__ == "__main__":
    main()
