from typing import NoReturn

from _clock import zone_names
from _days import date_of, days_before, is_leap, iso_start, ordinal_of, week_day

from typethon import inout

__all__ = ["DAYS", "MONTHS", "Scanned", "scanned"]

DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS = (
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
)
LONGER = {
    "D": "%m/%d/%y",
    "R": "%H:%M",
    "T": "%H:%M:%S",
    "X": "%H:%M:%S",
    "c": "%a %b %d %H:%M:%S %Y",
    "r": "%I:%M:%S %p",
    "x": "%m/%d/%y",
}
SAME = {"P": "p", "e": "d", "k": "H", "l": "I"}
LIMITS = {
    "G": (4, 4, 0, 9999),
    "H": (2, 1, 0, 23),
    "I": (2, 1, 1, 12),
    "M": (2, 1, 0, 59),
    "S": (2, 1, 0, 61),
    "U": (2, 1, 0, 53),
    "V": (2, 1, 0, 53),
    "W": (2, 1, 0, 53),
    "Y": (4, 4, 0, 9999),
    "d": (2, 1, 1, 31),
    "f": (6, 1, 0, 999999),
    "j": (3, 1, 1, 366),
    "m": (2, 1, 1, 12),
    "u": (1, 1, 1, 7),
    "w": (1, 1, 0, 6),
    "y": (2, 2, 0, 99),
}


class Scanned:
    def __init__(self) -> None:
        self.year: int = 1900
        self.month: int = 1
        self.day: int = 1
        self.hour: int = 0
        self.minute: int = 0
        self.second: int = 0
        self.week_day: int = -1
        self.year_day: int = -1
        self.is_dst: int = -1
        self.fraction: int = 0
        self.zone: str | None = None
        self.offset: int | None = None
        self.offset_fraction: int = 0


def names_of(kind: str) -> list[str]:
    if kind == "p":
        return ["am", "pm"]
    if kind == "Z":
        zones = zone_names()
        return ["utc", "gmt", zones[0].zone.lower(), zones[1].zone.lower()]
    full = [name.lower() for name in (DAYS if kind in "Aa" else MONTHS)]
    return full if kind in "AB" else [name[:3] for name in full]


def named_sizes(names: list[str], data: str, at: int) -> list[int]:
    return [len(name) for name in sorted(names, key=len, reverse=True) if data[at : at + len(name)].lower() == name]


def has_digits(data: str, at: int, count: int) -> bool:
    text = data[at : at + count]
    return len(text) == count and text.isascii() and text.isdigit()


def sixtieth(data: str, at: int) -> int:
    start = at + 1 if data[at : at + 1] == ":" else at
    return start + 2 if has_digits(data, start, 2) and int(data[start : start + 2]) < 60 else -1


def offset_sizes(data: str, at: int) -> list[int]:
    sign = data[at : at + 1]
    if sign == "Z":
        return [1]
    minutes = sixtieth(data, at + 3) if sign in ("+", "-") and has_digits(data, at + 1, 2) else -1
    if minutes < 0:
        return []
    sizes: list[int] = []
    seconds = sixtieth(data, minutes)
    if seconds >= 0:
        end = seconds + 1
        while data[seconds : seconds + 1] == "." and end < seconds + 7 and has_digits(data, end, 1):
            end += 1
        sizes.extend([stop - at for stop in range(end, seconds + 1, -1)])
        sizes.append(seconds - at)
    sizes.append(minutes - at)
    return sizes


def number_sizes(kind: str, data: str, at: int) -> list[int]:
    most, least, low, high = LIMITS[kind]
    sizes: list[int] = []
    for size in range(most, least - 1, -1):
        text = data[at : at + size]
        if has_digits(data, at, size) and low <= int(text) <= high and (kind != "V" or text != "00"):
            sizes.append(size)
    if kind in "HId" and data[at : at + 1] == " " and has_digits(data, at + 1, 1) and low <= int(data[at + 1]):
        sizes.append(2)
    return sizes


def sizes_of(token: str, data: str, at: int) -> list[int]:
    if token == " ":
        end = at
        while data[end : end + 1].isspace():
            end += 1
        return list(range(end - at, 0, -1))
    kind = token[1]
    if kind == "z":
        return offset_sizes(data, at)
    return named_sizes(names_of(kind), data, at) if kind in "AaBbpZ" else number_sizes(kind, data, at)


def matched(tokens: list[str], first: int, data: str, start: int, found: inout[dict[str, str]]) -> int:
    at = start
    for place in range(first, len(tokens)):
        token = tokens[place]
        if token == " " or len(token) == 2:
            for size in sizes_of(token, data, at):
                end = matched(tokens, place + 1, data, at + size, found)
                if end >= 0:
                    if token != " ":
                        found[token[1]] = data[at : at + size]
                    return end
            return -1
        letter = data[at : at + 1]
        if letter.lower()[:1] != token.lower()[:1] and letter.upper() != token.upper():
            return -1
        at += 1
    return at


def tokens_of(format: str) -> list[str]:
    tokens: list[str] = []
    at = 0
    while at < len(format):
        letter = format[at]
        at += 1
        if letter.isspace():
            while format[at : at + 1].isspace():
                at += 1
            tokens.append(" ")
        elif letter != "%":
            tokens.append(letter)
        elif format[at : at + 1].strip() == "":
            raise ValueError(f"stray % in format '{format}'")
        else:
            tokens.extend(directive(format[at], format))
            at += 1
    return tokens


def directive(kind: str, format: str) -> list[str]:
    if kind == "%":
        return ["%"]
    if kind in LONGER:
        return tokens_of(LONGER[kind])
    known = SAME.get(kind, kind)
    if known not in LIMITS and known not in "AaBbpZz":
        raise ValueError(f"'{kind}' is a bad directive in format '{format}'")
    return ["%" + known]


def check_once(tokens: list[str], format: str) -> None:
    seen: set[str] = set()
    for token in tokens:
        if len(token) == 2:
            if token in seen:
                raise Exception(f"redefinition of group name {token[1]!r} in format '{format}'")
            seen.add(token)


def with_week_day(text: str) -> NoReturn:
    raise ValueError(f"ISO {text} and a weekday directive ('%A', '%a', '%w', or '%u').")


def check_iso(found: dict[str, str], has_week_day: bool) -> None:
    if "G" in found:
        if "j" in found:
            raise ValueError(
                "Day of the year directive '%j' is not compatible with ISO year directive '%G'. Use '%Y' instead."
            )
        if "V" not in found or not has_week_day:
            with_week_day("year directive '%G' must be used with the ISO week directive '%V'")
    elif "V" in found:
        if ("y" not in found and "Y" not in found) or not has_week_day:
            with_week_day("week directive '%V' must be used with the ISO year directive '%G'")
        raise ValueError(
            "ISO week directive '%V' is incompatible with the year directive '%Y'. Use the ISO year '%G' instead."
        )


def last_of(found: dict[str, str], kinds: str) -> str:
    for kind in found:
        if kind in kinds:
            return kind
    return ""


def number(found: dict[str, str], kind: str, otherwise: int) -> int:
    return int(found[kind]) if kind in found else otherwise


def year_in(found: dict[str, str]) -> int:
    kind = last_of(found, "yY")
    if kind != "y":
        return number(found, "Y", -1)
    year = int(found["y"])
    return year + (2000 if year <= 68 else 1900)


def month_in(found: dict[str, str]) -> int:
    kind = last_of(found, "mBb")
    if kind in ("", "m"):
        return number(found, "m", 1)
    return names_of(kind).index(found[kind].lower()) + 1


def hour_in(found: dict[str, str]) -> int:
    if last_of(found, "HI") != "I":
        return number(found, "H", 0)
    return int(found["I"]) % 12 + (12 if found.get("p", "").lower() == "pm" else 0)


def week_day_in(found: dict[str, str]) -> int:
    kind = last_of(found, "Aawu")
    if kind == "":
        return -1
    return names_of(kind).index(found[kind].lower()) if kind in "Aa" else (int(found[kind]) + 6) % 7


def read_offset(made: inout[Scanned], text: str) -> None:
    if text == "Z":
        made.offset = 0
        return
    digits = text[:3] + text[4:] if text[3] == ":" else text
    if text[3] == ":" and len(digits) > 5:
        if digits[5] != ":":
            raise ValueError(f"Inconsistent use of : in {text}")
        digits = digits[:5] + digits[6:]
    sign = -1 if text[0] == "-" else 1
    seconds = int(digits[1:3]) * 3600 + int(digits[3:5]) * 60 + (int(digits[5:7]) if len(digits) > 5 else 0)
    made.offset = sign * seconds
    made.offset_fraction = sign * int(digits[8:].ljust(6, "0"))


def read_zone(made: inout[Scanned], name: str) -> None:
    made.zone = name
    zone = name.lower()
    zones = zone_names()
    if zone in ("utc", "gmt"):
        made.is_dst = 0
    elif zones[0].offset == zones[1].offset or zones[0].zone != zones[1].zone:
        made.is_dst = 0 if zone == zones[0].zone.lower() else 1


def day_of_week_number(year: int, week: int, day: int, from_monday: bool) -> int:
    first = week_day(days_before(year) + 1)
    if not from_monday:
        first, day = (first + 1) % 7, (day + 1) % 7
    return 1 + day - first if week == 0 else 1 + (7 - first) % 7 + 7 * (week - 1) + day


def iso_day(year: int, week: int, day: int) -> int:
    if year < 1:
        raise ValueError(f"Year is out of range: {year}")
    if week < 1 or iso_start(year) + (week - 1) * 7 >= iso_start(year + 1):
        raise ValueError(f"Invalid week: {week}")
    return iso_start(year) + (week - 1) * 7 + day


def read_days(made: inout[Scanned], found: dict[str, str]) -> None:
    year, month, day = year_in(found), month_in(found), number(found, "d", 1)
    is_leap_day = year < 0 and month == 2 and day == 29
    if year < 0:
        year = 1904 if is_leap_day else 1900
    made.week_day = week_day_in(found)
    days = number(found, "j", -1)
    week = last_of(found, "UW")
    if days < 0 and made.week_day >= 0 and week != "":
        days = day_of_week_number(year, int(found[week]), made.week_day, week == "W")
        if days <= 0:
            year -= 1
            days += 366 if is_leap(year) else 365
    if days >= 0:
        year, month, day = date_of(ordinal_of(year, 1, 1) + days - 1)
    elif "G" in found:
        year, month, day = date_of(iso_day(int(found["G"]), int(found["V"]), made.week_day))
    ordinal = ordinal_of(year, month, day)
    made.year_day = days if days >= 0 else ordinal - days_before(year)
    if made.week_day < 0:
        made.week_day = week_day(ordinal)
    made.year, made.month, made.day = 1900 if is_leap_day else year, month, day


def scanned(data: str, format: str) -> Scanned:
    tokens = tokens_of(format)
    check_once(tokens, format)
    found: dict[str, str] = {}
    end = matched(tokens, 0, data, 0, found)
    if end < 0:
        raise ValueError(f"time data {data!r} does not match format {format!r}")
    if end < len(data):
        raise ValueError(f"unconverted data remains: {data[end:]}")
    made = Scanned()
    if "z" in found:
        read_offset(made, found["z"])
    if "Z" in found:
        read_zone(made, found["Z"])
    check_iso(found, last_of(found, "Aawu") != "")
    read_days(made, found)
    made.hour, made.minute, made.second = hour_in(found), number(found, "M", 0), number(found, "S", 0)
    made.fraction = int(found.get("f", "").ljust(6, "0"))
    return made
