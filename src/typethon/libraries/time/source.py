import time

from typethon.middle.version import PYTHON

IMPORTS = """
from collections.abc import Iterator
from typethon import inout
"""
STRUCT = """
class _time_struct_time:
    def __init__(self, sequence: tuple[int, ...]) -> None:
        n = len(sequence)
        if n < 9:
            raise TypeError(f"time.struct_time() takes an at least 9-sequence ({n}-sequence given)")
        if n > 11:
            raise TypeError(f"time.struct_time() takes an at most 11-sequence ({n}-sequence given)")
        if n > 9:
            raise NotImplementedError("typethon takes the nine fields of a time.struct_time")
        self.ttw__parts: tuple[int, ...] = sequence
        self.ttw__zone: str | None = None
        self.ttw__offset: int | None = None

    @property
    def tm_year(self) -> int:
        return self.ttw__parts[0]

    @property
    def tm_mon(self) -> int:
        return self.ttw__parts[1]

    @property
    def tm_mday(self) -> int:
        return self.ttw__parts[2]

    @property
    def tm_hour(self) -> int:
        return self.ttw__parts[3]

    @property
    def tm_min(self) -> int:
        return self.ttw__parts[4]

    @property
    def tm_sec(self) -> int:
        return self.ttw__parts[5]

    @property
    def tm_wday(self) -> int:
        return self.ttw__parts[6]

    @property
    def tm_yday(self) -> int:
        return self.ttw__parts[7]

    @property
    def tm_isdst(self) -> int:
        return self.ttw__parts[8]

    @property
    def tm_zone(self) -> str | None:
        return self.ttw__zone

    @property
    def tm_gmtoff(self) -> int | None:
        return self.ttw__offset

    def __len__(self) -> int:
        return 9

    def __getitem__(self, index: int) -> int:
        at = index + 9 if index < 0 else index
        if at < 0 or at > 8:
            raise IndexError("tuple index out of range")
        return self.ttw__parts[at]

    def __iter__(self) -> Iterator[int]:
        for i in range(9):
            yield self.ttw__parts[i]

    def __eq__(self, other: object) -> bool:
        if isinstance(other, _time_struct_time):
            return self.ttw__parts == other.ttw__parts
        return NotImplemented

    def __lt__(self, other: "_time_struct_time") -> bool:
        return self.ttw__parts < other.ttw__parts

    def __repr__(self) -> str:
        names = "year mon mday hour min sec wday yday isdst".split()
        shown = [f"tm_{name}={self.ttw__parts[i]}" for i, name in enumerate(names)]
        return "time.struct_time(" + ", ".join(shown) + ")"
"""
CLOCK = """
def _time_whole(secs: int | float | None) -> int:
    if secs is None:
        return time.time_ns() // 1000000000
    if isinstance(secs, int):
        return secs
    if secs != secs:
        raise ValueError("Invalid value NaN (not a number)")
    if secs < -9223372036854775808.0 or secs >= 9223372036854775808.0:
        raise OverflowError("timestamp out of range for platform time_t")
    return int(secs // 1.0)


def _time_broken(secs: int, local: bool) -> _time_struct_time:
    ttw__native_tm_break(secs, local)
    made = _time_struct_time(tuple([ttw__native_tm_part(i) for i in range(9)]))
    made.ttw__zone = ttw__native_tm_zone()
    made.ttw__offset = ttw__native_tm_part(9)
    return made


def _time_gmtime(secs: int | float | None = None) -> _time_struct_time:
    return _time_broken(_time_whole(secs), False)


def _time_localtime(secs: int | float | None = None) -> _time_struct_time:
    return _time_broken(_time_whole(secs), True)


def _time_given(t: _time_struct_time) -> list[int]:
    parts = [t.ttw__parts[i] for i in range(9)]
    for n in parts:
        if n > 2147483647:
            raise OverflowError("signed integer is greater than maximum")
        if n < -2147483648:
            raise OverflowError("signed integer is less than minimum")
    if parts[0] < -2147481748:
        raise OverflowError("year out of range")
    day = parts[6] + 1
    parts[1] -= 1
    parts[6] = day % 7 if day >= 0 else -(-day % 7)
    parts[7] -= 1
    return parts


def _time_checked_date(parts: inout[list[int]]) -> None:
    if parts[1] == -1:
        parts[1] = 0
    elif parts[1] < 0 or parts[1] > 11:
        raise ValueError("month out of range")
    if parts[2] == 0:
        parts[2] = 1
    elif parts[2] < 0 or parts[2] > 31:
        raise ValueError("day of month out of range")


def _time_checked(t: _time_struct_time) -> list[int]:
    parts = _time_given(t)
    _time_checked_date(parts)
    if parts[3] < 0 or parts[3] > 23:
        raise ValueError("hour out of range")
    if parts[4] < 0 or parts[4] > 59:
        raise ValueError("minute out of range")
    if parts[5] < 0 or parts[5] > 61:
        raise ValueError("seconds out of range")
    if parts[6] < 0:
        raise ValueError("day of week out of range")
    if parts[7] == -1:
        parts[7] = 0
    elif parts[7] < 0 or parts[7] > 365:
        raise ValueError("day of year out of range")
    parts[8] = max(-1, min(1, parts[8]))
    return parts


def _time_put(parts: list[int]) -> None:
    for i, n in enumerate(parts):
        ttw__native_tm_put(i, n)


def _time_mktime(t: _time_struct_time) -> float:
    _time_put(_time_given(t))
    return ttw__native_tm_make()


def _time_strftime(format: str, t: _time_struct_time) -> str:
    _time_put(_time_checked(t))
    zone = t.ttw__zone
    offset = 0 if t.ttw__offset is None else t.ttw__offset
    return ttw__native_tm_format(format, "" if zone is None else zone, offset, zone is not None)


def _time_shown(t: _time_struct_time) -> str:
    p = _time_checked(t)
    day = "Sun Mon Tue Wed Thu Fri Sat".split()[p[6]]
    month = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[p[1]]
    return f"{day} {month}{p[2]:3d} {p[3]:02d}:{p[4]:02d}:{p[5]:02d} {p[0]}"


def _time_asctime(t: _time_struct_time | None = None) -> str:
    return _time_shown(_time_localtime()) if t is None else _time_shown(t)


def _time_ctime(secs: int | float | None = None) -> str:
    return _time_shown(_time_localtime(secs))
"""
SCAN = """
def _time_names(kind: str) -> list[str]:
    if kind == "p":
        return ["am", "pm"]
    if kind == "A" or kind == "a":
        full = "monday tuesday wednesday thursday friday saturday sunday".split()
    else:
        full = "january february march april may june july august september october november december".split()
    return full if kind == "A" or kind == "B" else [name[:3] for name in full]


def _time_zones() -> list[str]:
    half = 15778800
    start = time.time_ns() // 1000000000 // (2 * half) * (2 * half)
    ttw__native_tm_break(start, True)
    winter = ttw__native_tm_zone()
    winter_offset = ttw__native_tm_part(9)
    ttw__native_tm_break(start + half, True)
    summer = ttw__native_tm_zone()
    summer_offset = ttw__native_tm_part(9)
    if winter_offset == summer_offset:
        return [winter.lower()]
    if winter_offset > summer_offset:
        return [summer.lower(), winter.lower()]
    return [winter.lower(), summer.lower()]


def _time_named_sizes(names: list[str], data: str, at: int) -> list[int]:
    out: list[int] = []
    for name in sorted(names, key=len, reverse=True):
        if data[at : at + len(name)].lower() == name:
            out.append(len(name))
    return out


def _time_digits(data: str, at: int, count: int) -> bool:
    text = data[at : at + count]
    return len(text) == count and text.isascii() and text.isdigit()


def _time_sixtieth(data: str, at: int) -> int:
    start = at + 1 if data[at : at + 1] == ":" else at
    return start + 2 if _time_digits(data, start, 2) and int(data[start : start + 2]) < 60 else -1


def _time_offset_sizes(data: str, at: int) -> list[int]:
    sign = data[at : at + 1]
    if sign == "Z":
        return [1]
    minutes = -1
    if (sign == "+" or sign == "-") and _time_digits(data, at + 1, 2):
        minutes = _time_sixtieth(data, at + 3)
    if minutes < 0:
        return []
    out: list[int] = []
    seconds = _time_sixtieth(data, minutes)
    if seconds >= 0:
        end = seconds + 1
        while data[seconds : seconds + 1] == "." and end < seconds + 7 and _time_digits(data, end, 1):
            end += 1
        for stop in range(end, seconds + 1, -1):
            out.append(stop - at)
        out.append(seconds - at)
    out.append(minutes - at)
    return out


def _time_highest(kind: str) -> int:
    if kind == "H" or kind == "M":
        return 23 if kind == "H" else 59
    if kind == "S":
        return 61
    if kind == "d":
        return 31
    if kind == "j":
        return 366
    if kind == "w":
        return 6
    return 53 if kind in "UWV" else 12 if kind in "Im" else 7 if kind == "u" else 999999


def _time_number_sizes(kind: str, data: str, at: int) -> list[int]:
    most = 4 if kind in "YG" else 3 if kind == "j" else 6 if kind == "f" else 1 if kind in "wu" else 2
    least = most if kind in "YGy" else 1
    low = 1 if kind in "mdIju" else 0
    high = _time_highest(kind)
    out: list[int] = []
    for size in range(most, least - 1, -1):
        text = data[at : at + size]
        if _time_digits(data, at, size) and low <= int(text) <= high and (kind != "V" or text != "00"):
            out.append(size)
    if kind in "@SPACED@" and data[at : at + 1] == " " and _time_digits(data, at + 1, 1):
        if low <= int(data[at + 1 : at + 2]):
            out.append(2)
    return out


def _time_sizes(token: str, data: str, at: int) -> list[int]:
    if token == " ":
        end = at
        while data[end : end + 1].isspace():
            end += 1
        return [size for size in range(end - at, 0, -1)]
    kind = token[1:]
    if kind == "z":
        return _time_offset_sizes(data, at)
    if kind == "Z":
        return _time_named_sizes(["utc", "gmt"] + _time_zones(), data, at)
    if kind in "AaBbp":
        return _time_named_sizes(_time_names(kind), data, at)
    return _time_number_sizes(kind, data, at)


def _time_same_letter(a: str, b: str) -> bool:
    return a.lower() == b.lower() or a.upper() == b.upper()


def _time_match(tokens: list[str], first: int, data: str, start: int, found: inout[dict[str, str]]) -> int:
    at = start
    for i in range(first, len(tokens)):
        token = tokens[i]
        if token == " " or len(token) == 2:
            for size in _time_sizes(token, data, at):
                end = _time_match(tokens, i + 1, data, at + size, found)
                if end >= 0:
                    if token != " ":
                        found[token[1:]] = data[at : at + size]
                    return end
            return -1
        if not _time_same_letter(data[at : at + 1], token):
            return -1
        at += 1
    return at


def _time_bad(directive: str, format: str) -> str:
    @BAD@


def _time_tokens(format: str) -> list[str]:
    out: list[str] = []
    i = 0
    n = len(format)
    while i < n:
        ch = format[i]
        i += 1
        if ch.isspace():
            while i < n and format[i].isspace():
                i += 1
            out.append(" ")
        elif ch != "%":
            out.append(ch)
        elif i == n:
            raise ValueError(f"stray % in format '{format}'")
        else:
            out.extend(_time_directive(format[i], format))
            i += 1
    return out


def _time_directive(kind: str, format: str) -> list[str]:
    if kind == "%":
        return ["%"]
    if kind == "c":
        return _time_tokens("%a %b %d %H:%M:%S %Y")
    if kind == "x":
        return _time_tokens("%m/%d/%y")
    if kind == "X":
        return _time_tokens("%H:%M:%S")
    if kind not in "YymdHIMSjpbBaAfzZUWGVuw":
        raise ValueError(_time_bad(kind, format))
    return ["%" + kind]


def _time_unique(tokens: list[str], format: str) -> None:
    seen: set[str] = set()
    for token in tokens:
        if len(token) == 2:
            if token in seen:
                raise Exception(f"redefinition of group name {token[1:]!r} in format '{format}'")
            seen.add(token)
"""
DATES = """
def _time_leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def _time_month_days(year: int, month: int) -> int:
    if month == 2:
        return 29 if _time_leap(year) else 28
    return 30 if month in (4, 6, 9, 11) else 31


def _time_before(year: int) -> int:
    past = year - 1
    return past * 365 + past // 4 - past // 100 + past // 400


def _time_ordinal(year: int, month: int, day: int) -> int:
    if year < 1:
        raise ValueError(f"@YEAR@")
    last = _time_month_days(year, month)
    if day > last:
        raise ValueError(f"@DAY@")
    days = _time_before(year) + day
    for m in range(1, month):
        days += _time_month_days(year, m)
    return days


def _time_date_of(ordinal: int) -> tuple[int, int, int]:
    if ordinal < 1:
        raise ValueError("ordinal must be >= 1")
    year = ordinal * 400 // 146097 + 1
    while _time_before(year) >= ordinal:
        year -= 1
    if year > 9999:
        raise ValueError("year is out of range")
    day = ordinal - _time_before(year)
    month = 1
    while day > _time_month_days(year, month):
        day -= _time_month_days(year, month)
        month += 1
    return year, month, day


def _time_week_day(year: int, week: int, wday: int, monday: bool) -> int:
    first = (_time_ordinal(year, 1, 1) + 6) % 7
    day = wday
    if not monday:
        first = (first + 1) % 7
        day = (wday + 1) % 7
    if week == 0:
        return 1 + day - first
    return 1 + (7 - first) % 7 + 7 * (week - 1) + day


def _time_iso_day(year: int, week: int, wday: int) -> tuple[int, int]:
    first = _time_ordinal(year, 1, 1)
    shift = (first + 6) % 7
    @ISO_WEEK@
    total = first - shift + (7 if shift > 3 else 0) + (week - 1) * 7 + wday
    if total < first:
        return year - 1, total - _time_before(year - 1)
    @ISO_YEAR@
    return year, total - _time_before(year)
"""
READ = """
def _time_last(found: dict[str, str], kinds: str) -> str:
    for kind in found:
        if kind in kinds:
            return kind
    return ""


def _time_check_iso(found: dict[str, str]) -> None:
    wday = _time_last(found, "Aawu") != ""
    if "G" in found:
        if "j" in found:
            raise ValueError(
                "Day of the year directive '%j' is not compatible with ISO year directive '%G'. Use '%Y' instead."
            )
        if "V" not in found or not wday:
            raise ValueError(
                "ISO year directive '%G' must be used with the ISO week directive '%V' and a weekday "
                "directive ('%A', '%a', '%w', or '%u')."
            )
    elif "V" in found:
        if _time_last(found, "yY") == "" or not wday:
            raise ValueError(
                "ISO week directive '%V' must be used with the ISO year directive '%G' and a weekday "
                "directive ('%A', '%a', '%w', or '%u')."
            )
        raise ValueError(
            "ISO week directive '%V' is incompatible with the year directive '%Y'. Use the ISO year '%G' instead."
        )


def _time_year(found: dict[str, str]) -> int:
    kind = _time_last(found, "yY")
    if kind == "":
        return -1
    year = int(found[kind])
    if kind == "Y":
        return year
    return year + 2000 if year <= 68 else year + 1900


def _time_month(found: dict[str, str]) -> int:
    kind = _time_last(found, "mBb")
    if kind == "":
        return 1
    return int(found[kind]) if kind == "m" else _time_names(kind).index(found[kind].lower()) + 1


def _time_hour(found: dict[str, str]) -> int:
    kind = _time_last(found, "HI")
    if kind == "":
        return 0
    hour = int(found[kind])
    if kind == "H":
        return hour
    return hour % 12 + (12 if found.get("p", "").lower() == "pm" else 0)


def _time_weekday(found: dict[str, str]) -> int:
    kind = _time_last(found, "Aawu")
    if kind == "":
        return -1
    if kind == "A" or kind == "a":
        return _time_names(kind).index(found[kind].lower())
    return (int(found[kind]) + 6) % 7


def _time_offset(text: str) -> int:
    if text == "Z":
        return 0
    z = text
    if z[3] == ":":
        z = z[:3] + z[4:]
        if len(z) > 5:
            if z[5] != ":":
                raise ValueError(f"Inconsistent use of : in {text}")
            z = z[:5] + z[6:]
    seconds = int(z[1:3]) * 3600 + int(z[3:5]) * 60 + (int(z[5:7]) if len(z) > 5 else 0)
    return -seconds if z.startswith("-") else seconds


def _time_daylight(name: str) -> int:
    zone = name.lower()
    zones = _time_zones()
    if zone == "utc" or zone == "gmt":
        return 0
    if len(zones) == 2 and zones[0] == zones[1]:
        return -1
    return 0 if zone == zones[0] else 1


def _time_read(found: dict[str, str]) -> _time_struct_time:
    _time_check_iso(found)
    year = _time_year(found)
    month = _time_month(found)
    day = int(found.get("d", "1"))
    leap = year < 0 and month == 2 and day == 29
    if year < 0:
        year = 1904 if leap else 1900
    wday = _time_weekday(found)
    known = "j" in found
    days = int(found["j"]) if known else 0
    week = _time_last(found, "UW")
    if not known and wday >= 0 and week != "":
        known = True
        days = _time_week_day(year, int(found[week]), wday, week == "W")
        if days <= 0:
            year -= 1
            days += 366 if _time_leap(year) else 365
    elif not known and "G" in found:
        known = True
        year, days = _time_iso_day(int(found["G"]), int(found["V"]), wday)
    if known:
        year, month, day = _time_date_of(days + _time_ordinal(year, 1, 1) - 1)
    ordinal = _time_ordinal(year, month, day)
    if not known:
        days = ordinal - _time_before(year)
    if wday < 0:
        wday = (ordinal + 6) % 7
    zone = _time_daylight(found["Z"]) if "Z" in found else -1
    hour = _time_hour(found)
    minute = int(found.get("M", "0"))
    second = int(found.get("S", "0"))
    made = _time_struct_time((1900 if leap else year, month, day, hour, minute, second, wday, days, zone))
    if "Z" in found:
        made.ttw__zone = found["Z"]
    if "z" in found:
        made.ttw__offset = _time_offset(found["z"])
    return made


def _time_strptime(data_string: str, format: str = "%a %b %d %H:%M:%S %Y") -> _time_struct_time:
    tokens = _time_tokens(format)
    _time_unique(tokens, format)
    found: dict[str, str] = {}
    end = _time_match(tokens, 0, data_string, 0, found)
    if end < 0:
        raise ValueError(f"time data {data_string!r} does not match format {format!r}")
    if end < len(data_string):
        raise ValueError(f"unconverted data remains: {data_string[end:]}")
    return _time_read(found)
"""
ISO_CALENDAR = 312
STRAY_SPACE = 313
RANGES_SHOWN = 314
QUOTED_ONCE = r"""
    shown = "%" if directive.isspace() or directive in "\\.^$*+?(){}[]|" else directive
    return f"'{shown}' is a bad directive in format '{format}'"
"""
QUOTED = """
    if directive.isspace():
        return f"stray % in format '{format}'"
    return f"'{directive}' is a bad directive in format '{format}'"
"""
LONG_WEEK = """
    if week < 1 or week > 53 or (week == 53 and shift != 3 and not (shift == 2 and _time_leap(year))):
        raise ValueError(f"Invalid week: {week}")
"""
NEXT_YEAR = """
    if total > _time_before(year + 1):
        return year + 1, total - _time_before(year + 1)
"""


def takes_space(directive: str) -> bool:
    try:
        time.strptime(" 5", f"%{directive}")
    except ValueError:
        return False
    return True


def written() -> str:
    shown = PYTHON >= RANGES_SHOWN
    pieces = {
        "@SPACED@": "".join(filter(takes_space, "dHI")),
        "@BAD@": (QUOTED if PYTHON >= STRAY_SPACE else QUOTED_ONCE).strip(),
        "@YEAR@": "year must be in 1..9999, not {year}" if shown else "year {year} is out of range",
        "@DAY@": "day {day} must be in range 1..{last} for month {month} in year {year}"
        if shown
        else "day is out of range for month",
        "@ISO_WEEK@": LONG_WEEK.strip() if PYTHON >= ISO_CALENDAR else "pass",
        "@ISO_YEAR@": NEXT_YEAR.strip() if PYTHON >= ISO_CALENDAR else "pass",
    }
    text = "\n\n".join((IMPORTS, STRUCT, CLOCK, SCAN, DATES, READ))
    for mark, piece in pieces.items():
        text = text.replace(mark, piece)
    return text
