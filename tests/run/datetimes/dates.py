from datetime import date, timedelta


def attempt(year: int, month: int, day: int) -> str:
    try:
        return str(date(year, month, day))
    except ValueError as e:
        return f"ValueError: {e}"


def after(d: date, days: int) -> str:
    try:
        return str(d + timedelta(days=days))
    except OverflowError as e:
        return f"OverflowError: {e}"


def main() -> None:
    d = date(2024, 2, 29)
    print(d, repr(d), d.year, d.month, d.day)
    print(d.weekday(), d.isoweekday(), d.toordinal(), d.isocalendar().week, d.isocalendar().year)
    print(d + timedelta(days=1), d - timedelta(days=60), date(2024, 3, 1) - d)
    print(d.replace(year=2023, day=28), d.strftime("%Y/%m/%d %a %A %b %B %j %U %W %w %y %%"))
    print(date.fromisoformat("2024-02-29"), date.fromisoformat("20240229"), date.fromisoformat("2024-W09-4"))
    print(date.fromordinal(739000), date.fromisocalendar(2024, 9, 4), date.min, date.max)
    print(date(2024, 1, 1) < date(2024, 1, 2), d == date(2024, 2, 29), d != d, d >= date(2025, 1, 1))
    print(attempt(2023, 2, 29), attempt(2024, 13, 1), attempt(0, 1, 1), attempt(10000, 1, 1), attempt(2024, 4, 31))
    print(after(date.max, 1), after(date.min, -1), after(date(2024, 12, 31), 1))
    days = [date(2024, 5, 3), date(2023, 1, 1), date(2024, 1, 2)]
    seen: dict[date, int] = {}
    for x in days:
        seen[x] = len(seen)
    print(sorted(days), min(days[0], days[1]), max(days[0], days[1]), seen, date(2023, 1, 1) in days)
    print(f"{days[0]} {days[0]:%d.%m.%Y} {days[1]!s}", str(days[2]), len(str(days)))
    today = date.today()
    print(today.year >= 2024, (today - today).days, today + timedelta(0) == today)


if __name__ == "__main__":
    main()
