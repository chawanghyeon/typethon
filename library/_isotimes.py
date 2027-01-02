from typing import NamedTuple

from _days import iso_start, ordinal_of
from typethon import inout

__all__ = ["IsoTime", "in_week", "offset_text", "put_two", "read_date", "read_time", "separator_in", "time_text"]

DASH = 45
WEEK = 87
COLON = 58
POINT = 46
COMMA = 44
SECOND = 1000000


class IsoTime(NamedTuple):
    parts: tuple[int, int, int, int]
    is_next: bool
    offset: int | None


def byte_in(text: str, at: int) -> int:
    return raw_text_byte(text, at) if at < raw_text_bytes(text) else 0


def is_digit(byte: int) -> bool:
    return byte >= 48 and byte <= 57


def number_in(text: str, at: int, count: int) -> int:
    made = 0
    if at + count > raw_text_bytes(text):
        raise ValueError("Invalid isoformat string")
    for one in range(at, at + count):
        byte = raw_text_byte(text, one)
        if not is_digit(byte):
            raise ValueError("Invalid isoformat string")
        made = made * 10 + byte - 48
    return made


def separator_in(text: str) -> int:
    size = raw_text_bytes(text)
    if byte_in(text, 4) == DASH:
        if byte_in(text, 5) != WEEK:
            return 10
        if byte_in(text, 8) == DASH:
            return 8 if size > 10 and is_digit(raw_text_byte(text, 10)) else 10
        return 8
    if byte_in(text, 4) != WEEK:
        return 8
    at = 7
    while is_digit(byte_in(text, at)):
        at += 1
    if at < 9:
        return at
    return 7 if at % 2 == 0 else 8


def in_week(year: int, week: int, day: int) -> int:
    if year < 1 or year > 9999:
        raise ValueError(f"year must be in 1..9999, not {year}")
    start = iso_start(year)
    if week < 1 or week > 53 or week == 53 and iso_start(year + 1) - start < 371:
        raise ValueError(f"Invalid week: {week}")
    if day < 1 or day > 7:
        raise ValueError(f"Invalid weekday: {day} (range is [1, 7])")
    return start + (week - 1) * 7 + day - 1


def read_date(text: str, size: int, whole: str) -> int:
    parts = (0, 0, 0)
    try:
        if size != 7 and size != 8 and size != 10:
            raise ValueError("Invalid isoformat string")
        year = number_in(text, 0, 4)
        gap = 1 if byte_in(text, 4) == DASH else 0
        at = 4 + gap
        if byte_in(text, at) == WEEK:
            week, at, day = number_in(text, at + 1, 2), at + 3, 1
            if at < size:
                day = number_in(text, at + gap, 1)
                if (byte_in(text, at) == DASH) != (gap == 1):
                    raise ValueError("Inconsistent use of dash separator")
            return in_week(year, week, day)
        month = number_in(text, at, 2)
        if (byte_in(text, at + 2) == DASH) != (gap == 1):
            raise ValueError("Inconsistent use of dash separator")
        parts = (year, month, number_in(text, at + 2 + gap, 2))
    except ValueError:
        raise ValueError(f"Invalid isoformat string: {whole!r}") from None
    return ordinal_of(parts[0], parts[1], parts[2])


def clock_in(text: str, start: int, stop: int) -> tuple[int, int, int, int]:
    parts = [0, 0, 0]
    at = start
    gap = 1 if byte_in(text, start + 2) == COLON and start + 2 < stop else 0
    for one in range(3):
        if at + 2 > stop:
            raise ValueError("Invalid isoformat string")
        parts[one] = number_in(text, at, 2)
        at += 2
        if at >= stop or one == 2:
            break
        if gap == 1 and raw_text_byte(text, at) != COLON:
            raise ValueError("Invalid time separator")
        at += gap
    micros = 0
    if at < stop:
        byte = raw_text_byte(text, at)
        if byte in (POINT, COMMA) or gap == 1 and byte == COLON:
            at += 1
        elif gap == 1:
            raise ValueError("Invalid microsecond separator")
        known = min(stop - at, 6)
        if known == 0 or not all([is_digit(raw_text_byte(text, one)) for one in range(at, stop)]):
            raise ValueError("Non-digit values in fraction")
        micros = number_in(text, at, known)
        for _ in range(known, 6):
            micros *= 10
    return parts[0], parts[1], parts[2], micros


def zone_start(text: str, start: int) -> int:
    for at in range(start, raw_text_bytes(text)):
        if raw_text_byte(text, at) in (DASH, 43, 90):
            return at
    return -1


def zone_in(text: str, at: int, size: int) -> int:
    is_utc = raw_text_byte(text, at) == 90
    if is_utc and at + 1 == size:
        return 0
    if is_utc or size - at - 1 in (0, 1, 3):
        raise ValueError("Malformed time zone string")
    hour, minute, second, micros = clock_in(text, at + 1, size)
    made = ((hour * 60 + minute) * 60 + second) * SECOND + micros
    return -made if raw_text_byte(text, at) == DASH else made


def read_time(text: str, start: int, whole: str) -> IsoTime:
    try:
        size = raw_text_bytes(text)
        at = zone_start(text, start)
        parts = clock_in(text, start, size if at < 0 else at)
        offset = zone_in(text, at, size) if at >= 0 else None
        is_next = parts[0] == 24 and parts[1:] == (0, 0, 0)
        return IsoTime((0, 0, 0, 0) if is_next else parts, is_next, offset)
    except ValueError:
        raise ValueError(f"Invalid isoformat string: {whole!r}") from None


def put_two(out: inout[TextMaker], number: int) -> None:
    out.add_two(48 + number // 10, 48 + number % 10)


def put_parts(out: inout[TextMaker], seconds: int, micros: int, timespec: str) -> None:
    put_two(out, seconds // 3600)
    if timespec == "hours":
        return
    out.add_byte(COLON)
    put_two(out, seconds // 60 % 60)
    if timespec == "minutes":
        return
    out.add_byte(COLON)
    put_two(out, seconds % 60)
    if timespec == "milliseconds":
        out.add(f".{micros // 1000:03d}")
    elif timespec == "microseconds" or timespec == "auto" and micros != 0:
        out.add(f".{micros:06d}")
    elif timespec != "auto" and timespec != "seconds":
        raise ValueError("Unknown timespec value")


def time_text(out: inout[TextMaker], micros: int, timespec: str) -> None:
    put_parts(out, micros // SECOND, micros % SECOND, timespec)


def offset_text(out: inout[TextMaker], offset: int, between: str) -> None:
    out.add("-" if offset < 0 else "+")
    size = abs(offset)
    seconds, micros = size // SECOND, size % SECOND
    put_two(out, seconds // 3600)
    out.add(between)
    put_two(out, seconds // 60 % 60)
    if seconds % 60 != 0 or micros != 0:
        out.add(between)
        put_two(out, seconds % 60)
    if micros != 0:
        out.add(f".{micros:06d}")
