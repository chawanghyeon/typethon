from datetime import timedelta


def main() -> None:
    tick = 9007199254740993
    print(timedelta(microseconds=tick))
    print(timedelta(seconds=0.5, microseconds=tick))
    print(timedelta(hours=0.0, microseconds=tick) == timedelta(microseconds=tick))
    whole = timedelta(minutes=1.5, microseconds=-tick)
    print(whole.days, whole.seconds, whole.microseconds)
    print(timedelta(days=99999999, microseconds=1, milliseconds=0.25))


if __name__ == "__main__":
    main()
