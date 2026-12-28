from __future__ import annotations

import math
import time
from typing import Final

PYTHON: int = 0
DAY_NAMES: tuple[str, ...] = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTH_NAMES: tuple[str, ...] = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
DAYS: Final = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
MONTHS: Final = "jan feb mar apr may jun jul aug sep oct nov dec"
LONG_MONTHS: Final = "january february march april may june july august september october november december"
ZONES: Final = (
    " ut 0 utc 0 gmt 0 z 0 ast -400 adt -300 est -500 edt -400 cst -600 cdt -500 mst -700 mdt -600 pst -800 pdt -700 "
)


def zone_text(seconds: int) -> str:
    size = abs(seconds)
    text = f"{'-' if seconds < 0 else '+'}{size // 3600:02d}{size // 60 % 60:02d}"
    return text if size % 60 == 0 else f"{text}{size % 60:02d}"


def check_year(year: int) -> None:
    if not 1 <= year <= 9999:
        late = f"year must be in 1..9999, not {year}"
        raise ValueError(late if PYTHON >= 314 else f"year {year} is out of range")


def date_text(year: int, month: int, day: int, weekday: int, clock: str) -> str:
    check_year(year)
    return f"{DAY_NAMES[weekday]}, {day:02d} {MONTH_NAMES[month - 1]} {year:04d} {clock}"


def formatdate(timeval: int | float | None = None, localtime: bool = False, usegmt: bool = False) -> str:
    at = whole_seconds(time.time()) if timeval is None else whole_seconds(timeval)
    ttw__native_tm_break(at, localtime)
    zone = zone_text(ttw__native_tm_part(9)) if localtime else "GMT" if usegmt else "-0000"
    hour, minute, second = ttw__native_tm_part(3), ttw__native_tm_part(4), ttw__native_tm_part(5)
    clock = f"{hour:02d}:{minute:02d}:{second:02d} {zone}"
    year, month, day = ttw__native_tm_part(0), ttw__native_tm_part(1), ttw__native_tm_part(2)
    return date_text(year, month, day, ttw__native_tm_part(6), clock)


def whole_seconds(value: int | float) -> int:
    if isinstance(value, int):
        return value
    whole = math.floor(value)
    return whole + 1 if round((value - whole) * 1e6) >= 1000000 else whole


class DateParts:
    def __init__(self, numbers: list[int], zone: int, zoned: bool) -> None:
        self.year: int = numbers[0]
        self.month: int = numbers[1]
        self.day: int = numbers[2]
        self.hour: int = numbers[3]
        self.minute: int = numbers[4]
        self.second: int = numbers[5]
        self.zone: int = zone
        self.zoned: bool = zoned


def date_words(data: str) -> list[str]:
    words = data.split()
    if len(words) == 0:
        return words
    if words[0].endswith(",") or words[0].lower() in DAYS:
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
    return text[: len(text) - 1] if text.endswith(",") else text


def clock_words(text: str) -> list[str]:
    parts = text.split(":")
    if len(parts) == 1:
        parts = text.split(".")
    if len(parts) == 2:
        parts.append("0")
    return parts


def zone_seconds(text: str) -> int | None:
    name = text.lower()
    at = ZONES.find(f" {name} ") if name != "" and name.isalpha() else -1
    digits = text if at < 0 else ZONES[at + len(name) + 2 :].partition(" ")[0]
    try:
        value = int(digits)
    except ValueError:
        return None
    if value == 0 and digits.startswith("-"):
        return None
    size = abs(value)
    seconds = size // 100 * 3600 + size % 100 * 60
    return -seconds if value < 0 else seconds


def date_numbers(words: list[str]) -> list[int]:
    out: list[int] = []
    for word in words:
        try:
            out.append(int(word))
        except ValueError:
            return []
    return out


def read_date(data: str) -> DateParts | None:
    words = date_words(data)
    if len(words) < 5 or words[0] == "" or words[1] == "" or words[2] == "":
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
    if year == "":
        return None
    if not year[0].isdigit():
        year, zone = zone, year
    return date_of(year, month, without_comma(day), clock_words(without_comma(clock)), zone)


def date_of(year: str, month: int, day: str, clock: list[str], zone: str) -> DateParts | None:
    if len(clock) != 3:
        return None
    numbers = date_numbers([year, str(month), day, *clock])
    if len(numbers) == 0:
        return None
    if numbers[0] < 100:
        numbers[0] += 1900 if numbers[0] > 68 else 2000
    seconds = zone_seconds(zone)
    if seconds is None:
        return DateParts(numbers, 0, False)
    return DateParts(numbers, seconds, True)


def days_before(year: int, month: int, day: int) -> int:
    late = year - 1 if month < 3 else year
    shifted = month + 9 if month < 3 else month - 3
    return 365 * late + late // 4 - late // 100 + late // 400 + (153 * shifted + 2) // 5 + day - 719469


def is_real_date(found: DateParts) -> bool:
    if not (1 <= found.year <= 9999 and 1 <= found.month <= 12 and 0 <= found.hour <= 23):
        return False
    if not (0 <= found.minute <= 59 and 0 <= found.second <= 59 and abs(found.zone) < 86400):
        return False
    year = found.year + 1 if found.month == 12 else found.year
    size = days_before(year, found.month % 12 + 1, 1) - days_before(found.year, found.month, 1)
    return 1 <= found.day <= size
