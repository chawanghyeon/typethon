from datetime import datetime


def date(text: str) -> str:
    return text[:10]


def weekday(day=None) -> str:
    if day is None:
        return "no day"
    return f"{day.isoformat()} is day {day.isoweekday()}"


def main() -> None:
    moment = datetime(2024, 5, 6, 7, 8)
    print(date("2024-05-06T07:08"))
    print(weekday())
    print(weekday(moment.date()))


if __name__ == "__main__":
    main()
