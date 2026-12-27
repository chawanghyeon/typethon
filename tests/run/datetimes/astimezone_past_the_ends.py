from datetime import datetime, timedelta, timezone


def zone(hours: int) -> timezone:
    return timezone(timedelta(hours=hours))


def moved(at: datetime, hours: int, to: int) -> str:
    try:
        return str(at.replace(tzinfo=zone(hours)).astimezone(zone(to)))
    except OverflowError as e:
        return f"OverflowError {e}"


def main() -> None:
    print(moved(datetime.min, -1, 2), moved(datetime.max, 1, -2))
    print(moved(datetime.min, 1, 2), moved(datetime.max, -1, -2))
    print(moved(datetime.min, 1, -2), moved(datetime.max, -1, 3))
    print(moved(datetime.min, 0, 0), moved(datetime(2024, 5, 1), 9, -5))
    east = zone(9)
    first = datetime.min.replace(tzinfo=east)
    print(first.astimezone(east) == first)


if __name__ == "__main__":
    main()
