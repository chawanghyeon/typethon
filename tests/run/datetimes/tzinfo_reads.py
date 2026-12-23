from datetime import UTC, date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo


def in_utc(when: datetime) -> datetime:
    if when.tzinfo is None:
        return when.replace(tzinfo=UTC)
    return when.astimezone(UTC)


def shown(when: datetime) -> str:
    zone = when.tzinfo
    if zone is None:
        return "naive"
    return f"{zone} {zone!r}"


def beside(day: date, other: datetime) -> datetime:
    zone = other.tzinfo
    if zone is not None:
        return datetime.combine(day, time(8, 30), tzinfo=zone)
    return datetime.combine(day, time(8, 30))


def main() -> None:
    naive = datetime(2024, 5, 6, 7, 8)
    seoul = timezone(timedelta(hours=9))
    values = [
        naive,
        naive.replace(tzinfo=UTC),
        naive.replace(tzinfo=seoul),
        naive.replace(tzinfo=ZoneInfo("Europe/Paris")),
    ]
    for when in values:
        print(in_utc(when), shown(when), when.tzinfo is not None)
        print(beside(date(2024, 1, 2), when), datetime(2024, 1, 1, tzinfo=when.tzinfo))
        print(repr(naive.replace(tzinfo=when.tzinfo)), datetime.fromtimestamp(0, when.tzinfo) == values[0])
    print(values[1].tzinfo == values[1].astimezone(UTC).tzinfo, values[1].tzinfo == values[2].tzinfo)
    clock = time(9, 0, tzinfo=seoul)
    print(clock.tzinfo, time(9, 0).tzinfo is None, time(1, 2, tzinfo=clock.tzinfo))
    print(datetime.combine(date(2024, 1, 2), clock), datetime.combine(date(2024, 1, 2), clock, None))
    local = values[1].astimezone()
    print(local.tzinfo is None, local.tzname(), local.dst(), local.strftime("%z %Z"), local == values[1])
    print(repr(local), local.astimezone(None) == local, naive.astimezone().isoformat())
    print(shown(local), local + timedelta(days=200))


if __name__ == "__main__":
    main()
