from __future__ import annotations

import math
import os
import time
from typing import Final, Self, TypeVar

from typethon import inout
from typethon.libraries.email.coding.definitions import encoded_word
from typethon.libraries.socket.definitions import getfqdn

T = TypeVar("T")
SPECIALS: Final = '()<>@,:;."[]'
LINE_BLANKS: Final = " \t\r\n"
ATOM_ENDS: Final = '()<>@,:;."[] \t\r\n'
PHRASE_ENDS: Final = '()<>@,:;"[] \t\r\n'
NAME_SPECIALS: Final = '][\\()<>@,:;".'
DAY_NAMES: tuple[str, ...] = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTH_NAMES: tuple[str, ...] = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
DAYS: Final = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
MONTHS: Final = "jan feb mar apr may jun jul aug sep oct nov dec"
LONG_MONTHS: Final = "january february march april may june july august september october november december"
ZONES: Final = (
    " ut 0 utc 0 gmt 0 z 0 ast -400 adt -300 est -500 edt -400 cst -600 cdt -500 mst -700 mdt -600 pst -800 pdt -700 "
)
LARGEST: Final = 9223372036854775807


def quote(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


def unquote(text: str) -> str:
    if len(text) > 1:
        if text.startswith('"') and text.endswith('"'):
            return text[1 : len(text) - 1].replace("\\\\", "\\").replace('\\"', '"')
        if text.startswith("<") and text.endswith(">"):
            return text[1 : len(text) - 1]
    return text


def escaped_letters(text: str) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []
    escape = False
    for at, letter in enumerate(text):
        if escape:
            out.append((at, "\\" + letter))
            escape = False
        elif letter == "\\":
            escape = True
        else:
            out.append((at, letter))
    if escape:
        out.append((len(text) - 1, "\\"))
    return out


def without_quoted_names(text: str) -> str:
    if '"' not in text:
        return text
    start = 0
    opened = -1
    out: list[str] = []
    for at, letter in escaped_letters(text):
        if letter == '"':
            if opened < 0:
                opened = at
            else:
                if start != opened:
                    out.append(text[start:opened])
                start = at + 1
                opened = -1
    if start < len(text):
        out.append(text[start:])
    return "".join(out)


def closes_comments(text: str) -> bool:
    depth = 0
    for _, letter in escaped_letters(without_quoted_names(text)):
        if letter == "(":
            depth += 1
        elif letter == ")":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


class AddressReader:
    def __init__(self, field: str) -> None:
        self.field: str = field
        self.pos: int = 0
        self.comments: list[str] = []

    def here(self) -> str:
        return self.field[self.pos : self.pos + 1]

    def skip(self: inout[Self]) -> str:
        blanks: list[str] = []
        while self.pos < len(self.field):
            letter = self.here()
            if letter == "(":
                comment = self.delimited(")\r", True)
                self.comments.append(comment)
            elif letter in LINE_BLANKS:
                if letter == " " or letter == "\t":
                    blanks.append(letter)
                self.pos += 1
            else:
                break
        return "".join(blanks)

    def delimited(self: inout[Self], ends: str, comments: bool) -> str:
        out: list[str] = []
        escape = False
        self.pos += 1
        while self.pos < len(self.field):
            letter = self.here()
            if escape:
                out.append(letter)
                escape = False
            elif letter in ends:
                self.pos += 1
                break
            elif comments and letter == "(":
                out.append(self.delimited(ends, True))
                continue
            elif letter == "\\":
                escape = True
            else:
                out.append(letter)
            self.pos += 1
        return "".join(out)

    def atom(self: inout[Self], ends: str) -> str:
        start = self.pos
        while self.pos < len(self.field) and self.here() not in ends:
            self.pos += 1
        return self.field[start : self.pos]

    def phrases(self: inout[Self]) -> list[str]:
        out: list[str] = []
        while self.pos < len(self.field):
            letter = self.here()
            if letter in LINE_BLANKS:
                self.pos += 1
            elif letter == '"':
                out.append(self.delimited('"\r', False))
            elif letter == "(":
                comment = self.delimited(")\r", True)
                self.comments.append(comment)
            elif letter in PHRASE_ENDS:
                break
            else:
                out.append(self.atom(PHRASE_ENDS))
        return out

    def addresses(self: inout[Self]) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        while self.pos < len(self.field):
            found = self.address()
            if len(found) > 0:
                out.extend(found)
            else:
                out.append(("", ""))
        return out

    def address(self: inout[Self]) -> list[tuple[str, str]]:
        self.comments = []
        self.skip()
        start = self.pos
        words = self.phrases()
        self.skip()
        found = self.address_after(words, start)
        self.skip()
        if self.here() == ",":
            self.pos += 1
        return found

    def address_after(self: inout[Self], words: list[str], start: int) -> list[tuple[str, str]]:
        letter = self.here()
        found: list[tuple[str, str]] = []
        if letter == "." or letter == "@":
            self.pos = start
            spec = self.local_and_domain()
            found.append((" ".join(self.comments), spec))
        elif letter == ":":
            return self.group()
        elif letter == "<":
            route = self.route()
            name = " ".join(words)
            if len(self.comments) > 0:
                name += " (" + " ".join(self.comments) + ")"
            found.append((name, route))
        elif len(words) > 0:
            found.append((" ".join(self.comments), words[0]))
        elif letter != "" and letter in SPECIALS:
            self.pos += 1
        return found

    def group(self: inout[Self]) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        self.pos += 1
        while self.pos < len(self.field):
            self.skip()
            if self.here() == ";":
                self.pos += 1
                break
            out.extend(self.address())
        return out

    def route(self: inout[Self]) -> str:
        self.pos += 1
        self.skip()
        source = False
        while self.pos < len(self.field):
            letter = self.here()
            if source:
                self.domain()
                source = False
            elif letter == ">":
                self.pos += 1
                return ""
            elif letter == "@":
                self.pos += 1
                source = True
            elif letter == ":":
                self.pos += 1
            else:
                spec = self.local_and_domain()
                self.pos += 1
                return spec
            self.skip()
        return ""

    def local_and_domain(self: inout[Self]) -> str:
        parts = self.local_part()
        if self.here() != "@":
            return "".join(parts)
        parts.append("@")
        self.pos += 1
        self.skip()
        domain = self.domain()
        return "" if domain == "" else "".join(parts) + domain

    def local_part(self: inout[Self]) -> list[str]:
        parts: list[str] = []
        self.skip()
        while self.pos < len(self.field):
            letter = self.here()
            if letter == ".":
                drop_blank(parts)
                parts.append(".")
                self.pos += 1
                self.skip()
                continue
            if letter == '"':
                parts.append('"' + quote(self.delimited('"\r', False)) + '"')
            elif letter in ATOM_ENDS:
                drop_blank(parts)
                break
            else:
                parts.append(self.atom(ATOM_ENDS))
            blanks = self.skip()
            if blanks != "":
                parts.append(blanks)
        return parts

    def domain(self: inout[Self]) -> str:
        out: list[str] = []
        while self.pos < len(self.field):
            letter = self.here()
            if letter == " " or letter == "\t":
                self.pos += 1
            elif letter == "(":
                comment = self.delimited(")\r", True)
                self.comments.append(comment)
            elif letter == "[":
                out.append("[" + self.delimited("]\r", False) + "]")
            elif letter == ".":
                self.pos += 1
                out.append(".")
            elif letter == "@":
                return ""
            elif letter in ATOM_ENDS:
                break
            else:
                out.append(self.atom(ATOM_ENDS))
        return "".join(out)


def drop_blank(parts: inout[list[str]]) -> None:
    if len(parts) > 0 and parts[len(parts) - 1].strip() == "":
        parts.pop()


def read_addresses(field: str) -> list[tuple[str, str]]:
    return AddressReader(field).addresses()


def checked_field(text: str) -> str:
    return text if closes_comments(text) else "('', '')"


def checked_addresses(field: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for name, address in read_addresses(field):
        if "[" in address:
            out.append(("", ""))
        else:
            out.append((name, address))
    return out


def parseaddr(addr: str, *, strict: bool = True) -> tuple[str, str]:
    if not strict:
        loose = read_addresses(addr)
        return loose[0] if len(loose) > 0 else ("", "")
    found = checked_addresses(checked_field(addr))
    return found[0] if len(found) == 1 else ("", "")


def getaddresses(fieldvalues: list[str], *, strict: bool = True) -> list[tuple[str, str]]:
    if not strict:
        return read_addresses(", ".join(fieldvalues))
    fields = [checked_field(value) for value in fieldvalues]
    found = checked_addresses(", ".join(fields))
    wanted = 0
    for field in fields:
        wanted += 1 + without_quoted_names(field).count(",")
    if len(found) != wanted:
        return [("", "")]
    return found


def formataddr(pair: tuple[str, str], charset: str = "utf-8") -> str:
    name, address = pair
    address.encode("ascii")
    if name == "":
        return address
    if not name.isascii():
        return f"{encoded_word(name, charset)} <{address}>"
    mark = ""
    for letter in name:
        if letter in NAME_SPECIALS:
            mark = '"'
    return f"{mark}{quote(name)}{mark} <{address}>"


def zone_text(seconds: int) -> str:
    size = abs(seconds)
    text = f"{'-' if seconds < 0 else '+'}{size // 3600:02d}{size // 60 % 60:02d}"
    return text if size % 60 == 0 else f"{text}{size % 60:02d}"


def date_text(year: int, month: int, day: int, weekday: int, clock: str) -> str:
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


def format_datetime(dt: T, usegmt: bool = False) -> str:
    zone = dt.strftime("%z")
    if usegmt:
        if dt.ttw__tzkind() != 1 or dt.ttw__tzvalue() != 0:
            raise ValueError("usegmt option requires a UTC datetime")
        zone = "GMT"
    elif zone == "":
        zone = "-0000"
    clock = f"{dt.hour:02d}:{dt.minute:02d}:{dt.second:02d} {zone}"
    return date_text(dt.year, dt.month, dt.day, dt.weekday(), clock)


def make_msgid(idstring: str | None = None, domain: str | None = None) -> str:
    middle = "" if idstring is None else "." + idstring
    host = getfqdn() if domain is None else domain
    return f"<{int(time.time() * 100)}.{os.getpid()}.{ttw__native_random_below(LARGEST)}{middle}@{host}>"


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


def parsedate(data: str) -> tuple[int, int, int, int, int, int, int, int, int] | None:
    found = read_date(data)
    if found is None:
        return None
    return (found.year, found.month, found.day, found.hour, found.minute, found.second, 0, 1, -1)


def parsedate_tz(data: str) -> tuple[int, int, int, int, int, int, int, int, int, int] | None:
    found = read_date(data)
    if found is None:
        return None
    return (found.year, found.month, found.day, found.hour, found.minute, found.second, 0, 1, -1, found.zone)


def days_before(year: int, month: int, day: int) -> int:
    late = year - 1 if month < 3 else year
    shifted = month + 9 if month < 3 else month - 3
    return 365 * late + late // 4 - late // 100 + late // 400 + (153 * shifted + 2) // 5 + day - 719469


def mktime_tz(data: tuple[int, int, int, int, int, int, int, int, int, int]) -> int:
    if data[1] < 1 or data[1] > 12:
        raise ValueError("month must be in 1..12")
    days = days_before(data[0], data[1], data[2])
    return days * 86400 + data[3] * 3600 + data[4] * 60 + data[5] - data[9]


def parsedate_to_datetime(data: str, like: T) -> T:
    found = read_date(data)
    if found is None:
        raise ValueError(f'Invalid date value or format "{data}"')
    mode = 1 if found.zoned else 0
    offset = ttw__native_email_zone(found.zone)
    return ttw__native_email_datetime(
        found.year, found.month, found.day, found.hour, found.minute, found.second, mode, offset
    )
