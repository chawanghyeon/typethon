from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone, tzinfo
from typing import Self
from zoneinfo import ZoneInfo

from typethon import inout

SEOUL = timezone(timedelta(hours=9))


@dataclass
class Place:
    name: str
    zone: tzinfo


class Clock:
    def __init__(self, zone: tzinfo | None) -> None:
        self.zone: tzinfo | None = zone

    def turn(self: inout[Self], zone: ZoneInfo) -> None:
        self.zone = zone

    def at(self, hour: int) -> str:
        return datetime(2024, 7, 2, hour, tzinfo=self.zone).isoformat()


def shown(when: datetime, zone: tzinfo) -> str:
    return when.astimezone(zone).isoformat()


def named(name: str) -> tzinfo:
    if name == "utc":
        return UTC
    return SEOUL if name == "seoul" else ZoneInfo(name)


def found(name: str) -> tzinfo | None:
    return None if name == "" else ZoneInfo(name)


def fixed(hours: int) -> timezone | None:
    return timezone(timedelta(hours=hours)) if hours else None


def stamped(when: datetime, zone: tzinfo | None = None) -> datetime:
    return when.replace(tzinfo=zone)


def main() -> None:
    noon = datetime(2024, 1, 2, 12, tzinfo=UTC)
    print(shown(noon, UTC), shown(noon, ZoneInfo("Europe/Paris")), shown(noon, SEOUL))
    for name in ("utc", "seoul", "America/New_York"):
        print(shown(noon, named(name)), named(name))
    print(found("") is None, found("Asia/Tokyo"))
    clock = Clock(UTC)
    print(clock.at(3))
    clock.turn(ZoneInfo("Europe/London"))
    print(clock.at(4), Clock(None).at(5))
    print(stamped(noon), stamped(noon, SEOUL), stamped(noon, fixed(3)), stamped(noon, fixed(0)))
    places = [Place("a", UTC), Place("b", ZoneInfo("Asia/Seoul"))]
    print([shown(noon, place.zone) for place in places])
    zones: list[tzinfo] = [UTC, ZoneInfo("Asia/Seoul"), SEOUL]
    zones.append(ZoneInfo("Europe/Paris"))
    print([str(zone) for zone in zones])
    zone: tzinfo = SEOUL
    print(shown(noon, zone))
    zone = ZoneInfo("Asia/Tokyo")
    print(shown(noon, zone))


if __name__ == "__main__":
    main()
