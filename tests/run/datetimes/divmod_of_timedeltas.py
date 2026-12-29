from datetime import timedelta


def parts(span: timedelta, unit: timedelta) -> str:
    try:
        count, rest = divmod(span, unit)
    except ZeroDivisionError as e:
        return str(e)
    return f"{count} and {rest}"


def main() -> None:
    hour = timedelta(hours=1)
    for minutes in (0, 59, 60, 135, -10):
        print(parts(timedelta(minutes=minutes), hour), parts(timedelta(minutes=minutes), -hour))
    print(parts(hour, timedelta()), divmod(hour, timedelta(microseconds=7)))


if __name__ == "__main__":
    main()
