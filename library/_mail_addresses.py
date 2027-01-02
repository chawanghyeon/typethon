import os
import time
from datetime import UTC, datetime, timedelta, timezone
from random import randrange
from socket import getfqdn
from typing import Self

from typethon import inout
from _mail_coding import encoded_word
from _days import ordinal_of
from _maildates import date_text, read_date, zone_text
from _headers import unquoted

__all__ = [
    "ATOM_ENDS",
    "AddressReader",
    "EPOCH",
    "LARGEST",
    "LINE_BLANKS",
    "NAME_SPECIALS",
    "PHRASE_ENDS",
    "SPECIALS",
    "checked_addresses",
    "checked_field",
    "closes_comments",
    "drop_blank",
    "escaped_letters",
    "format_datetime",
    "formataddr",
    "getaddresses",
    "make_msgid",
    "mktime_tz",
    "parseaddr",
    "parsedate",
    "parsedate_to_datetime",
    "parsedate_tz",
    "quote",
    "read_addresses",
    "unquote",
    "without_quoted_names",
]

SPECIALS = '()<>@,:;."[]'
LINE_BLANKS = " \t\r\n"
ATOM_ENDS = '()<>@,:;."[] \t\r\n'
PHRASE_ENDS = '()<>@,:;"[] \t\r\n'
NAME_SPECIALS = '][\\()<>@,:;".'
EPOCH = 719163
LARGEST = 9223372036854775807


def quote(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


def unquote(text: str) -> str:
    return unquoted(text)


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


def format_datetime(dt: datetime, usegmt: bool = False) -> str:
    offset = dt.utcoffset()
    zone = "-0000" if offset is None else zone_text(int(offset.total_seconds()))
    if usegmt:
        if dt.tzinfo is None or dt.tzinfo != UTC:
            raise ValueError("usegmt option requires a UTC datetime")
        zone = "GMT"
    return date_text((dt.year, dt.month, dt.day), dt.weekday(), (dt.hour, dt.minute, dt.second), zone)


def make_msgid(idstring: str | None = None, domain: str | None = None) -> str:
    middle = "" if idstring is None else "." + idstring
    host = getfqdn() if domain is None else domain
    return f"<{int(time.time() * 100)}.{os.getpid()}.{randrange(LARGEST)}{middle}@{host}>"


def parsedate(data: str) -> tuple[int, int, int, int, int, int, int, int, int] | None:
    found = read_date(data)
    if found is None:
        return None
    n = found.numbers
    return (n[0], n[1], n[2], n[3], n[4], n[5], 0, 1, -1)


def parsedate_tz(data: str) -> tuple[int, int, int, int, int, int, int, int, int, int | None] | None:
    found = read_date(data)
    if found is None:
        return None
    n = found.numbers
    return (n[0], n[1], n[2], n[3], n[4], n[5], 0, 1, -1, found.zone)


def mktime_tz(data: tuple[int, int, int, int, int, int, int, int, int, int | None]) -> int:
    zone = data[9]
    if zone is None:
        return int(time.mktime((data[0], data[1], data[2], data[3], data[4], data[5], data[6], data[7], -1)))
    if data[0] < 1 or data[0] > 9999:
        raise ValueError(f"year must be in 1..9999, not {data[0]}")
    if data[1] < 1 or data[1] > 12:
        raise ValueError("month must be in 1..12")
    days = ordinal_of(data[0], data[1], 1) + data[2] - 1 - EPOCH
    return days * 86400 + data[3] * 3600 + data[4] * 60 + data[5] - zone


def parsedate_to_datetime(data: str) -> datetime:
    found = read_date(data)
    if found is None:
        raise ValueError(f'Invalid date value or format "{data}"')
    n = found.numbers
    zone = None if found.zone is None else timezone(timedelta(seconds=found.zone))
    return datetime(n[0], n[1], n[2], n[3], n[4], n[5], tzinfo=zone)
