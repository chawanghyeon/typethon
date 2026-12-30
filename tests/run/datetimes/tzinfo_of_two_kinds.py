from datetime import UTC, datetime, timedelta, timezone
from zoneinfo import ZoneInfo


def zone_of(name: str) -> ZoneInfo:
    print("zone of", name)
    return ZoneInfo(name)


def main() -> None:
    a = ZoneInfo("Asia/Seoul")
    b = timezone(timedelta(hours=2))
    maybe: ZoneInfo | None = None
    for first in (True, False):
        print(datetime(2024, 1, 1, tzinfo=a if first else b))
        print(datetime(2024, 1, 1, tzinfo=a if first else UTC))
        print(datetime(2024, 1, 1, tzinfo=a if first else None))
        print(datetime(2024, 1, 1, tzinfo=ZoneInfo("Europe/Paris") if first else a))
        print(datetime(2024, 1, 1, tzinfo=zone_of("Europe/Rome") if first else a))
        print(datetime(2024, 1, 1, tzinfo=maybe or a), datetime(2024, 1, 1, tzinfo=maybe or zone_of("Asia/Tokyo")))
        print(datetime(2024, 1, 1).replace(tzinfo=maybe if maybe is not None else UTC))
        maybe = a


if __name__ == "__main__":
    main()
