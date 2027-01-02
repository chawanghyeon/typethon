__all__ = ["date_of", "days_before", "days_in_month", "is_leap", "iso_start", "ordinal_of", "week_day"]


def is_leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def days_in_month(year: int, month: int) -> int:
    if month == 2:
        return 29 if is_leap(year) else 28
    return 30 if month in (4, 6, 9, 11) else 31


def days_before(year: int) -> int:
    past = year - 1
    return past * 365 + past // 4 - past // 100 + past // 400


def before_month(year: int, month: int) -> int:
    days = (153 * ((month + 9) % 12) + 2) // 5
    return days - 306 if month < 3 else days + (60 if is_leap(year) else 59)


def ordinal_of(year: int, month: int, day: int) -> int:
    if year < 1 or year > 9999:
        raise ValueError(f"year must be in 1..9999, not {year}")
    if month < 1 or month > 12:
        raise ValueError(f"month must be in 1..12, not {month}")
    last = days_in_month(year, month)
    if day < 1 or day > last:
        raise ValueError(f"day {day} must be in range 1..{last} for month {month} in year {year}")
    return days_before(year) + before_month(year, month) + day


def date_of(ordinal: int) -> tuple[int, int, int]:
    spots = 4 * (ordinal + 305) + 3
    century = spots // 146097
    scaled = 2939745 * (spots % 146097 | 3)
    in_year = (scaled & 4294967295) // 11758980
    months = 2141 * in_year + 197913
    year = century * 100 + (scaled >> 32)
    month, day = months >> 16, (months & 65535) // 2141 + 1
    return (year + 1, month - 12, day) if in_year > 305 else (year, month, day)


def week_day(ordinal: int) -> int:
    return (ordinal + 6) % 7


def iso_start(year: int) -> int:
    first = days_before(year) + 1
    day = week_day(first)
    return first - day + (7 if day > 3 else 0)
