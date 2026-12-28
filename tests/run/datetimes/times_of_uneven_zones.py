from datetime import UTC, datetime, time, timedelta, timezone


def compare(a: time, b: time) -> None:
    print(a == b, a != b, a < b, a > b, a <= b, a >= b, min(a, b), max(a, b))


def main() -> None:
    near = timezone(timedelta(microseconds=5))
    hour = timezone(timedelta(hours=1, microseconds=7))
    west = timezone(timedelta(microseconds=-5))
    noon = time(1, 0, tzinfo=UTC)
    compare(time(1, 0, tzinfo=near), noon)
    compare(time(2, 0, tzinfo=hour), noon)
    compare(time(1, 0, 0, 5, tzinfo=near), noon)
    compare(time(1, 0, tzinfo=west), noon)
    compare(time(0, 59, 59, tzinfo=west), noon)
    compare(time(1, 0, 0, 5, tzinfo=near), time(1, 0, 0, 6, tzinfo=near))
    print(datetime(2024, 1, 1, tzinfo=near) == datetime(2024, 1, 1, tzinfo=UTC))
    print(datetime(2024, 1, 1, tzinfo=near) < datetime(2024, 1, 1, tzinfo=UTC))
    late = timezone(timedelta(hours=1))
    print(len({noon, time(1, 0, tzinfo=near)}), len({noon, time(2, 0, tzinfo=late)}))
    known = {noon}
    print(time(2, 0, tzinfo=late) in known)


if __name__ == "__main__":
    main()
