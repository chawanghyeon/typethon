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
    days = ordinal + 305
    era = days // 146097
    in_era = days % 146097
    of_era = (in_era - in_era // 1460 + in_era // 36524 - in_era // 146096) // 365
    in_year = in_era - (365 * of_era + of_era // 4 - of_era // 100)
    from_march = (5 * in_year + 2) // 153
    day = in_year - (153 * from_march + 2) // 5 + 1
    month = from_march + 3 if from_march < 10 else from_march - 9
    return era * 400 + of_era + (1 if month < 3 else 0), month, day


def week_day(ordinal: int) -> int:
    return (ordinal + 6) % 7


def iso_start(year: int) -> int:
    first = days_before(year) + 1
    day = week_day(first)
    return first - day + (7 if day > 3 else 0)
