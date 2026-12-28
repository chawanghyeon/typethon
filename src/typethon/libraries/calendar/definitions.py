from __future__ import annotations

from typing import Final, Protocol

MONDAY: Final = 0
TUESDAY: Final = 1
WEDNESDAY: Final = 2
THURSDAY: Final = 3
FRIDAY: Final = 4
SATURDAY: Final = 5
SUNDAY: Final = 6
EPOCH: Final = 719163
PYTHON: Final = 311

day_name: list[str] = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
day_abbr: list[str] = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
month_name: list[str] = [
    "",
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
month_abbr: list[str] = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


class IllegalMonthError(ValueError):
    def __init__(self, month: int) -> None:
        self.month: int = month

    def __str__(self) -> str:
        return f"bad month number {self.month}; must be 1-12"


def isleap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def leapdays(y1: int, y2: int) -> int:
    first = y1 - 1
    last = y2 - 1
    return (last // 4 - first // 4) - (last // 100 - first // 100) + (last // 400 - first // 400)


def days_in_month(year: int, month: int) -> int:
    if month == 2:
        return 29 if isleap(year) else 28
    return 30 if month in [4, 6, 9, 11] else 31


def check_month(month: int) -> None:
    if month < 1 or month > 12:
        raise ValueError(f"month must be in 1..12, not {month}" if PYTHON >= 314 else "month must be in 1..12")


def days_before(year: int, month: int) -> int:
    before = year - 1
    days = before * 365 + before // 4 - before // 100 + before // 400
    for m in range(1, month):
        days += days_in_month(year, m)
    return days


def weekday(year: int, month: int, day: int) -> int:
    y = year if 1 <= year <= 9999 else 2000 + year % 400
    check_month(month)
    last = days_in_month(y, month)
    if day < 1 or day > last:
        text = f"day {day} must be in range 1..{last} for month {month} in year {y}"
        raise ValueError(text if PYTHON >= 314 else "day is out of range for month")
    return (days_before(y, month) + day + 6) % 7


class struct_time(Protocol):
    @property
    def tm_year(self) -> int: ...

    @property
    def tm_mon(self) -> int: ...

    @property
    def tm_mday(self) -> int: ...

    @property
    def tm_hour(self) -> int: ...

    @property
    def tm_min(self) -> int: ...

    @property
    def tm_sec(self) -> int: ...


def timegm(given: struct_time) -> int:
    year = given.tm_year
    if year < 1 or year > 9999:
        raise ValueError(f"year must be in 1..9999, not {year}" if PYTHON >= 314 else f"year {year} is out of range")
    check_month(given.tm_mon)
    days = days_before(year, given.tm_mon) - EPOCH + given.tm_mday
    return ((days * 24 + given.tm_hour) * 60 + given.tm_min) * 60 + given.tm_sec


def monthrange(year: int, month: int) -> tuple[int, int]:
    if month < 1 or month > 12:
        raise IllegalMonthError(month)
    return weekday(year, month, 1), days_in_month(year, month)


def monthcalendar(year: int, month: int) -> list[list[int]]:
    first, count = monthrange(year, month)
    days = [0] * first + list(range(1, count + 1)) + [0] * ((0 - first - count) % 7)
    weeks: list[list[int]] = []
    for start in range(0, len(days), 7):
        weeks.append(days[start : start + 7])
    return weeks


__all__ = [
    "FRIDAY",
    "MONDAY",
    "SATURDAY",
    "SUNDAY",
    "THURSDAY",
    "TUESDAY",
    "WEDNESDAY",
    "IllegalMonthError",
    "day_abbr",
    "day_name",
    "isleap",
    "leapdays",
    "month_abbr",
    "month_name",
    "monthcalendar",
    "monthrange",
    "timegm",
    "weekday",
]
