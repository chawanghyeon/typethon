from datetime import date, datetime, timedelta


def shown(day: date) -> str:
    return day.isoformat()


def next_day(at: datetime) -> date:
    return at + timedelta(days=1)


def main() -> None:
    now = datetime(2024, 1, 2, 3)
    print(shown(now), next_day(now))
    day: date = now
    print(day)


if __name__ == "__main__":
    main()
