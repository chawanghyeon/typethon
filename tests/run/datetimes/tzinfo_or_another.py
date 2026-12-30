from datetime import UTC, datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo


def at(zone: timezone | None) -> datetime:
    return datetime(2024, 1, 2, 3, tzinfo=zone or UTC)


def moved(when: datetime) -> datetime:
    return when.replace(tzinfo=when.tzinfo or UTC)


def there(when: datetime, zone: tzinfo | None = None) -> str:
    return when.astimezone(zone or timezone(timedelta(hours=9))).isoformat()


def picked(a: datetime, b: datetime, first: bool) -> datetime:
    return a.replace(tzinfo=a.tzinfo if first else b.tzinfo)


def either(a: datetime, zone: ZoneInfo) -> datetime:
    return datetime(2024, 5, 1, tzinfo=a.tzinfo or zone)


def main() -> None:
    print(at(None), at(timezone(timedelta(hours=2))))
    print(moved(datetime(2024, 1, 1)), moved(at(timezone(timedelta(hours=1)))))
    seoul = ZoneInfo("Asia/Seoul")
    print(either(at(None), seoul), either(datetime(2024, 1, 1), seoul))
    east = either(datetime(2020, 1, 1), seoul)
    for first in (True, False):
        print(
            picked(at(None), datetime(2024, 1, 1), first),
            picked(datetime(2024, 1, 1), east, first),
        )
    print(there(at(None)), there(at(None), UTC))


if __name__ == "__main__":
    main()
