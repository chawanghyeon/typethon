from datetime import UTC, datetime, timedelta, timezone
from zoneinfo import ZoneInfo


def show(dt: datetime) -> None:
    print(dt.isoformat(), dt.fold, dt.utcoffset(), dt.tzname(), dt.strftime("%Z %z"), dt.timestamp())


def beyond_the_range() -> str:
    try:
        return str(datetime(1, 1, 1, tzinfo=ZoneInfo("Asia/Seoul")).astimezone(UTC))
    except OverflowError as e:
        return f"OverflowError: {e}"


def beyond_the_end() -> str:
    try:
        return str(datetime(9999, 12, 31, 20, tzinfo=UTC).astimezone(ZoneInfo("Asia/Seoul")))
    except OverflowError as e:
        return f"OverflowError: {e}"


def main() -> None:
    ny = ZoneInfo("America/New_York")
    seoul = ZoneInfo("Asia/Seoul")
    london = ZoneInfo("Europe/London")
    howe = ZoneInfo("Australia/Lord_Howe")
    base = datetime(2024, 11, 3, 4, 30, tzinfo=UTC)
    for hours in range(4):
        show((base + timedelta(hours=hours)).astimezone(ny))
    spring = datetime(2024, 3, 10, 6, 30, tzinfo=UTC)
    for hours in range(3):
        show((spring + timedelta(hours=hours)).astimezone(ny))
    moment = datetime(2024, 10, 5, 15, 0, tzinfo=UTC)
    for zone in [seoul, london, howe, ny]:
        show(moment.astimezone(zone))
    for stamp in [0, 1710054000, 1730611800, 1730615400, 2524608000, 4102444800, -2208988800]:
        show(datetime.fromtimestamp(stamp, ny))
        show(datetime.fromtimestamp(stamp, tz=seoul))
    show(datetime.fromtimestamp(1730611800.25, london))
    local = datetime(2024, 11, 3, 1, 30, tzinfo=ny)
    show(local.replace(fold=1))
    show(local.replace(tzinfo=seoul))
    show(local.replace(tzinfo=seoul, hour=9, fold=1))
    show(local.replace(fold=1).astimezone(ny))
    show(local.astimezone(timezone(timedelta(hours=-5))))
    show(local.astimezone(seoul).astimezone(ny))
    naive = datetime(2024, 3, 10, 2, 30)
    show(naive.replace(tzinfo=ny))
    show(naive.replace(tzinfo=ny, fold=1))
    show(naive.replace(tzinfo=howe, month=10, day=6, hour=2, minute=15))
    print(local.replace(tzinfo=None), local.replace(tzinfo=UTC), local.replace(tzinfo=None).tzname(), local.utcoffset())
    print(beyond_the_range(), beyond_the_end())
    stamp = datetime.now(seoul)
    off = stamp.utcoffset()
    if off is not None:
        print(off == timedelta(hours=9), stamp.tzname(), stamp.year >= 2024)
    other = datetime.now(tz=ny).astimezone(UTC)
    print(other.tzname(), other.year >= 2024, datetime.now(UTC).utcoffset())


if __name__ == "__main__":
    main()
