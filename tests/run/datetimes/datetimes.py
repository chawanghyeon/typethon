from datetime import UTC, date, datetime, time, timedelta, timezone


def parse(text: str) -> str:
    try:
        return datetime.fromisoformat(text).isoformat()
    except ValueError as e:
        return f"ValueError: {e}"


def order(a: datetime, b: datetime) -> str:
    try:
        return str(a < b)
    except TypeError as e:
        return f"TypeError: {e}"


def read(text: str, form: str) -> str:
    try:
        return str(datetime.strptime(text, form))
    except ValueError as e:
        return f"ValueError: {e}"


def main() -> None:
    dt = datetime(2024, 3, 9, 14, 5, 6, 789)
    print(dt, repr(dt), dt.isoformat(), dt.isoformat(" ", "seconds"), dt.isoformat(timespec="minutes"))
    print(dt.date(), dt.time(), dt.year, dt.hour, dt.minute, dt.second, dt.microsecond, dt.fold)
    utc = datetime(2024, 3, 9, 14, 5, 6, tzinfo=UTC)
    seoul = utc.astimezone(timezone(timedelta(hours=9)))
    print(utc, seoul, repr(seoul), utc == seoul, utc.timestamp(), seoul.date())
    print(datetime.fromtimestamp(1700000000, UTC), datetime.fromtimestamp(1700000000.25, UTC))
    print(parse("2024-03-09T14:05:06+09:00"), parse("2024-03-09 14:05:06.5Z"), parse("2024-03-09"))
    print(parse("20240309T140506"), parse("2024-W10-6T14:05"), parse("2024-03-09T25:00"), parse("nope"))
    print(read("2024-03-09 14:05", "%Y-%m-%d %H:%M"), read("09 Mar 24 02:05 PM", "%d %b %y %I:%M %p"))
    print(read("2024-03-09", "%Y-%m-%d %H"), read("2024-03-09 x", "%Y-%m-%d"), read("2024-03-09 +0900", "%Y-%m-%d %z"))
    print(dt.strftime("%A %d %B %Y %I:%M %p %f %H%M%S"), seoul.strftime("%z %Z %Y"))
    print(order(dt, utc), order(utc, seoul), dt == utc, dt < datetime(2025, 1, 1), utc <= seoul)
    print(datetime.combine(date(2024, 1, 2), time(3, 4, 5)), time(3, 4, 5, 6), repr(time(3, 4)), time(3, 4).isoformat())
    print(dt + timedelta(days=30, hours=12), dt - timedelta(microseconds=790), dt - datetime(2024, 1, 1), seoul - utc)
    print(dt.replace(hour=0, minute=0), dt.replace(tzinfo=UTC), utc.replace(tzinfo=None), seoul.replace(year=2020))
    print(dt.weekday(), dt.isoweekday(), dt.toordinal(), dt.isocalendar().week, datetime.fromordinal(739000))
    print(datetime.min, datetime.max, time.min, time.max, UTC, repr(UTC))
    now = datetime.now()
    aware = datetime.now(UTC)
    print(now.year >= 2024, aware - aware, aware.year >= 2024, (datetime.today() - now).days)


if __name__ == "__main__":
    main()
