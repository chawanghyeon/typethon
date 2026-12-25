from datetime import date, timedelta

_Date = date


def first() -> _Date:
    return _Date(2024, 1, 1)


def after(day: _Date, days: int) -> _Date:
    return day + timedelta(days=days)
