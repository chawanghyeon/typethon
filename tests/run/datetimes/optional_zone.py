from datetime import UTC, datetime, time, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo


class Clock:
    def __init__(self, zone: timezone | None) -> None:
        self.zone: timezone | None = zone

    def at(self, hour: int) -> datetime:
        return datetime(2024, 1, 2, hour, tzinfo=self.zone)


def fixed(zone: timezone | None) -> datetime:
    return datetime(2024, 5, 6, 7, 8, tzinfo=zone)


def named(when: datetime, zone: ZoneInfo | None) -> datetime:
    return when.replace(tzinfo=zone)


def either(when: datetime, zone: tzinfo | None) -> datetime:
    return when.replace(tzinfo=zone)


def daily(zone: timezone | None) -> time:
    return time(9, 30, tzinfo=zone)


def main() -> None:
    seoul = timezone(timedelta(hours=9))
    print(fixed(None), fixed(seoul), fixed(UTC))
    print(named(fixed(seoul), None), named(fixed(None), ZoneInfo("Europe/Paris")))
    print(either(fixed(None), fixed(seoul).tzinfo), either(fixed(seoul), None))
    print(daily(None), daily(seoul), Clock(None).at(3), Clock(seoul).at(4))


if __name__ == "__main__":
    main()
