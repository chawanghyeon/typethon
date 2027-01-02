from datetime import date, datetime


def week(day: date) -> int:
    return day.isocalendar().week


def main() -> None:
    now = datetime(2024, 5, 6, 7, 8)
    print(week(now))
    print(now - date(2024, 5, 1))
    print(now < date(2024, 5, 1))


if __name__ == "__main__":
    main()
