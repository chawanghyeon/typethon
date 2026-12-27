from datetime import date, datetime


def of_week(day: int) -> None:
    try:
        print(date.fromisocalendar(9999, 52, day))
    except ValueError as e:
        print("ValueError", e)


def of_text(text: str) -> None:
    try:
        print(date.fromisoformat(text))
    except ValueError as e:
        print("date", e)
    try:
        print(datetime.fromisoformat(text + "T01:02"))
    except ValueError as e:
        print("datetime", e)


def main() -> None:
    print(date.fromisocalendar(1, 1, 1))
    of_week(5)
    of_week(6)
    for text in ("9999-W52-5", "9999-W52-7", "9999W526", "9999-W53-1"):
        of_text(text)


if __name__ == "__main__":
    main()
