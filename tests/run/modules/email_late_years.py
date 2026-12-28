from email.utils import formatdate, mktime_tz, parsedate_tz


def dated(at: int) -> None:
    try:
        print(formatdate(at, usegmt=True))
    except ValueError as e:
        print("ValueError", e)


def seconds(text: str) -> None:
    parts = parsedate_tz(text)
    if parts is None:
        print(text, None)
        return
    try:
        print(text, mktime_tz(parts))
    except ValueError as e:
        print("ValueError", e)


def main() -> None:
    for at in [253402300799, 253402300800, -62135596800, -62135596801]:
        dated(at)
    seconds("Fri, 31 Dec 9999 23:59:59 +0000")
    seconds("1 Jan 10000 00:00:00 +0000")
    seconds("1 Jan 12000 00:00:00 +0100")


if __name__ == "__main__":
    main()
