from datetime import timedelta


def ratio(length: timedelta, step: timedelta) -> str:
    try:
        count = length // step
    except OverflowError:
        return "as far as it goes"
    return "as far as it goes" if (count > 0) == (length > timedelta(0)) else f"wrong sign: {count}"


def main() -> None:
    step = timedelta(microseconds=1)
    print(timedelta(days=100000000) // step, timedelta(days=-100000000) // step)
    print(timedelta(days=200000000) // timedelta(microseconds=2))
    print(ratio(timedelta(days=150000000), step), ratio(timedelta(days=-150000000), step))
    print(ratio(timedelta.max, timedelta.resolution), ratio(timedelta.min, timedelta.resolution))


if __name__ == "__main__":
    main()
