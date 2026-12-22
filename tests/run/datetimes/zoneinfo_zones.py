from datetime import datetime
from zoneinfo import ZoneInfo


def show(dt: datetime) -> None:
    print(dt.isoformat(), dt.fold, dt.utcoffset(), dt.dst(), dt.tzname(), dt.strftime("%Z %z"), dt.timestamp())


def moments(zone: ZoneInfo) -> list[datetime]:
    found: list[datetime] = []
    for year in [1850, 1901, 1942, 1945, 1970, 1988, 2024, 2037, 2038, 2050, 2100]:
        found.append(datetime(year, 1, 15, 12, 30, tzinfo=zone))
        found.append(datetime(year, 7, 15, 12, 30, tzinfo=zone))
    return found


def edges(zone: ZoneInfo, wall: datetime) -> None:
    show(wall.replace(tzinfo=zone, fold=0))
    show(wall.replace(tzinfo=zone, fold=1))


def main() -> None:
    for key in ["Asia/Seoul", "America/New_York", "Europe/London", "Australia/Lord_Howe", "UTC", "Asia/Kolkata"]:
        print(key)
        for dt in moments(ZoneInfo(key)):
            show(dt)
    ny = ZoneInfo("America/New_York")
    edges(ny, datetime(2024, 3, 10, 2, 30))
    edges(ny, datetime(2024, 11, 3, 1, 30))
    edges(ny, datetime(2024, 3, 10, 1, 59))
    edges(ny, datetime(2024, 3, 10, 3, 0))
    edges(ny, datetime(2050, 3, 13, 2, 30))
    edges(ny, datetime(2050, 11, 6, 1, 30))
    london = ZoneInfo("Europe/London")
    edges(london, datetime(2024, 3, 31, 1, 30))
    edges(london, datetime(2024, 10, 27, 1, 30))
    edges(london, datetime(1970, 6, 1, 12, 0))
    edges(london, datetime(2050, 3, 27, 1, 30))
    edges(london, datetime(2050, 10, 30, 1, 30))
    howe = ZoneInfo("Australia/Lord_Howe")
    edges(howe, datetime(2024, 10, 6, 2, 15))
    edges(howe, datetime(2024, 4, 7, 1, 45))
    edges(howe, datetime(2050, 10, 2, 2, 15))
    edges(howe, datetime(2050, 4, 3, 1, 45))
    seoul = ZoneInfo("Asia/Seoul")
    edges(seoul, datetime(1988, 5, 8, 2, 30))
    edges(seoul, datetime(1988, 10, 9, 2, 30))
    print(f"{datetime(2024, 11, 3, 1, 30, tzinfo=ny, fold=1):%Y-%m-%d %H:%M %Z %z}")
    print(
        datetime(2024, 11, 3, 1, 30, tzinfo=ny).isoformat(" ", "minutes"),
        repr(datetime(2024, 11, 3, 1, 30, tzinfo=ny, fold=1)),
    )
    print(datetime(2024, 7, 1, tzinfo=seoul), repr(datetime(2024, 7, 1, 9, 5, 7, 8, tzinfo=howe)))


if __name__ == "__main__":
    main()
