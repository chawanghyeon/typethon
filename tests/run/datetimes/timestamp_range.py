from datetime import UTC, date, datetime, timedelta, timezone

STAMPS = [
    0.0,
    1700000000.25,
    -0.5,
    1700000000000.0,
    20000000000000.0,
    -63000000000.0,
    1e30,
    -1e30,
    float("inf"),
    float("nan"),
]


def moment(stamp: float) -> str:
    try:
        return str(datetime.fromtimestamp(stamp, UTC))
    except ValueError:
        return "ValueError"
    except OverflowError:
        return "OverflowError"


def day(stamp: float) -> str:
    try:
        return str(date.fromtimestamp(stamp).year)
    except ValueError:
        return "ValueError"
    except OverflowError:
        return "OverflowError"


def main() -> None:
    for stamp in STAMPS:
        print(moment(stamp))
    for stamp in [1700000000.0, 1700000000000.0, 20000000000000.0, 1e30, float("inf")]:
        print(day(stamp))
    try:
        datetime.fromtimestamp(253402300799, timezone(timedelta(hours=9)))
    except OverflowError as e:
        print(e)


if __name__ == "__main__":
    main()
