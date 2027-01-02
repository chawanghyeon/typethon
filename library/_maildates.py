import math
import time

from _clock import broken
from _days import days_in_month, ordinal_of

__all__ = ["DAY_NAMES", "MONTH_NAMES", "DateParts", "date_text", "formatdate", "moment_of", "read_date", "zone_text"]

DAY_NAMES: tuple[str, ...] = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTH_NAMES: tuple[str, ...] = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec"
LONG_MONTHS = "january february march april may june july august september october november december"
ZONES = " ut 0 utc 0 gmt 0 z 0 ast -400 adt -300 est -500 edt -400 cst -600 cdt -500 mst -700 mdt -600 pst -800 pdt -700 "
EPOCH = 719163


def zone_text(seconds: int) -> str:
    size = abs(seconds)
    text = f"{'-' if seconds < 0 else '+'}{size // 3600:02d}{size // 60 % 60:02d}"
    return text if size % 60 == 0 else f"{text}{size % 60:02d}"


def date_text(day: tuple[int, int, int], weekday: int, clock: tuple[int, int, int], zone: str) -> str:
    year, month, date = day
    hour, minute, second = clock
    shown = f"{DAY_NAMES[weekday]}, {date:02d} {MONTH_NAMES[month - 1]} {year:04d}"
    return f"{shown} {hour:02d}:{minute:02d}:{second:02d} {zone}"


def whole_seconds(value: int | float) -> int:
    if isinstance(value, int):
        return value
    whole = math.floor(value)
    return whole + 1 if round((value - whole) * 1e6) >= 1000000 else whole


def formatdate(timeval: int | float | None = None, localtime: bool = False, usegmt: bool = False) -> str:
    now = broken(whole_seconds(time.time() if timeval is None else timeval), localtime)
    zone = zone_text(now.offset) if localtime else "GMT" if usegmt else "-0000"
    f = now.fields
    if f[0] < 1 or f[0] > 9999:
        raise ValueError(f"year must be in 1..9999, not {f[0]}")
    return date_text((f[0], f[1], f[2]), f[6], (f[3], f[4], f[5]), zone)


class DateParts:
    def __init__(self, numbers: tuple[int, ...], zone: int | None) -> None:
        self.numbers: tuple[int, ...] = numbers
        self.zone: int | None = zone


def date_words(data: str) -> list[str]:
    words = data.split()
    if len(words) == 0:
        return words
    if words[0].endswith(",") or words[0].lower() in ("mon", "tue", "wed", "thu", "fri", "sat", "sun"):
        words.pop(0)
    else:
        words[0] = words[0].rpartition(",")[2]
    if len(words) == 3 and words[0].count("-") == 2:
        words = words[0].split("-") + words[1:]
    if len(words) == 4:
        text = words[3]
        at = text.find("+") if "+" in text else text.find("-")
        if at > 0:
            words[3] = text[:at]
            words.append(text[at:])
        else:
            words.append("")
    return words[:5]


def month_number(text: str) -> int:
    for names in (MONTHS, LONG_MONTHS):
        found = names.split(" ")
        if text in found:
            return found.index(text) + 1
    return 0


def without_comma(text: str) -> str:
    return text.removesuffix(",")


def clock_words(text: str) -> list[str]:
    parts = text.split(":")
    if len(parts) == 1:
        parts = text.split(".")
    if len(parts) == 2:
        parts.append("0")
    return parts


def zone_seconds(text: str) -> int | None:
    name = text.lower()
    at = ZONES.find(f" {name} ") if name.isalpha() else -1
    digits = text if at < 0 else ZONES[at + len(name) + 2 :].partition(" ")[0]
    try:
        value = int(digits)
    except (ValueError, OverflowError):
        return None
    if value == 0 and digits.startswith("-"):
        return None
    size = abs(value)
    seconds = size // 100 * 3600 + size % 100 * 60
    return -seconds if value < 0 else seconds


def read_date(data: str) -> DateParts | None:
    words = date_words(data)
    if len(words) < 5 or not words[0] or not words[1] or not words[2]:
        return None
    day, month = words[0], month_number(words[1].lower())
    if month == 0:
        day, month = words[1].lower(), month_number(words[0].lower())
    if month == 0:
        return None
    year, clock, zone = words[2], words[3], words[4]
    if year.find(":") > 0:
        year, clock = clock, year
    year = without_comma(year)
    if not year:
        return None
    if not year[0].isdigit():
        year, zone = zone, year
    return parts_of((year, month, without_comma(day)), clock_words(without_comma(clock)), zone)


def parts_of(date: tuple[str, int, str], clock: list[str], zone: str) -> DateParts | None:
    if len(clock) != 3:
        return None
    try:
        year, day = int(date[0]), int(date[2])
        hour, minute, second = int(clock[0]), int(clock[1]), int(clock[2])
    except (ValueError, OverflowError):
        return None
    if year < 100:
        year += 1900 if year > 68 else 2000
    return DateParts((year, date[1], day, hour, minute, second), zone_seconds(zone))


def moment_of(parts: DateParts) -> int | None:
    n = parts.numbers
    year, month, day, hour, minute, second = n[0], n[1], n[2], n[3], n[4], n[5]
    if not (1 <= year <= 9999 and 1 <= month <= 12 and 1 <= day <= days_in_month(year, month)):
        return None
    if not (0 <= hour <= 23 and 0 <= minute <= 59 and 0 <= second <= 59):
        return None
    zone = parts.zone or 0
    if abs(zone) >= 86400:
        return None
    return (ordinal_of(year, month, day) - EPOCH) * 86400 + hour * 3600 + minute * 60 + second - zone
