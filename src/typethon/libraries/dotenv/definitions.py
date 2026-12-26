from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Self

from typethon import inout

ESCAPES = {
    "\\": "\\",
    "'": "'",
    '"': '"',
    "a": "\a",
    "b": "\b",
    "f": "\f",
    "n": "\n",
    "r": "\r",
    "t": "\t",
    "v": "\v",
}
DISABLED = ("1", "true", "t", "yes", "y")


class ParseError(ValueError):
    pass


def blanks(text: str, start: int) -> int:
    i = start
    while i < len(text) and text[i].isspace() and text[i] not in "\r\n":
        i += 1
    return i


def space(text: str, start: int) -> int:
    i = start
    while i < len(text) and text[i].isspace():
        i += 1
    return i


def rest(text: str, start: int) -> int:
    i = start
    while i < len(text) and text[i] not in "\r\n":
        i += 1
    return i


def closing(text: str, start: int, quote: str) -> int:
    i = start
    while i < len(text):
        if text[i] == "\\":
            i += 2
        elif text[i] == quote:
            return i
        else:
            i += 1
    return -1


def unescaped(raw: str, double: bool) -> str:
    out: list[str] = []
    i = 0
    while i < len(raw):
        after = raw[i + 1 : i + 2]
        if raw[i] == "\\" and after in ESCAPES and (double or after == "'" or after == "\\"):
            out.append(ESCAPES[after])
            i += 2
        else:
            out.append(raw[i])
            i += 1
    return "".join(out)


def plain(raw: str) -> str:
    i = 0
    while i < len(raw):
        after = space(raw, i)
        if after > i and raw[after : after + 1] == "#":
            return raw[:i].rstrip()
        i = max(after, i + 1)
    return raw.rstrip()


def key_at(text: str, start: int) -> tuple[int, str | None]:
    first = text[start : start + 1]
    if first == "#":
        return start, None
    if first == "'":
        end = text.find("'", start + 1)
        if end <= start + 1:
            raise ParseError
        return end + 1, text[start + 1 : end]
    i = start
    while i < len(text) and text[i] not in "=#" and not text[i].isspace():
        i += 1
    if i == start:
        raise ParseError
    return i, text[start:i]


def value_at(text: str, start: int) -> tuple[int, str]:
    first = text[start : start + 1]
    if first == "'" or first == '"':
        end = closing(text, start + 1, first)
        if end < 0:
            raise ParseError
        return end + 1, unescaped(text[start + 1 : end], first == '"')
    end = rest(text, start)
    return end, plain(text[start:end])


class Reader:
    def __init__(self, text: str) -> None:
        self.text: str = text
        self.ttw__at: int = 0

    def pair(self: inout[Self]) -> tuple[str | None, str | None]:
        text = self.text
        if text[self.ttw__at : self.ttw__at + 6] == "export" and blanks(text, self.ttw__at + 6) > self.ttw__at + 6:
            self.ttw__at = blanks(text, self.ttw__at + 6)
        after, key = key_at(text, self.ttw__at)
        self.ttw__at = blanks(text, after)
        value: str | None = None
        if text[self.ttw__at : self.ttw__at + 1] == "=":
            self.ttw__at += 1
            begin = blanks(text, self.ttw__at)
            spaced = begin > self.ttw__at
            self.ttw__at = begin
            value = ""
            if not spaced or text[begin : begin + 1] != "#":
                self.ttw__at, value = value_at(text, begin)
        begin = blanks(text, self.ttw__at)
        if text[begin : begin + 1] == "#":
            begin = rest(text, begin)
        if begin < len(text) and text[begin] not in "\r\n":
            raise ParseError
        self.ttw__at = begin + 1
        return key, value

    def ttw__following(self: inout[Self]) -> tuple[str | None, str | None]:
        line = self.text[: self.ttw__at].count("\n") + 1
        self.ttw__at = space(self.text, self.ttw__at)
        if self.ttw__at >= len(self.text):
            return None, None
        try:
            return self.pair()
        except ParseError:
            ttw__native_fs_warn(f"python-dotenv could not parse statement starting at line {line}")
            self.ttw__at = rest(self.text, self.ttw__at) + 1
            return None, None


def pairs(text: str) -> Iterator[tuple[str, str | None]]:
    reader = Reader(text)
    while reader.ttw__at < len(text):
        key, value = reader.ttw__following()
        if key is not None:
            yield key, value


def looked_up(name: str, default: str, override: bool, found: dict[str, str | None]) -> str:
    held = os.environ.get(name)
    if held is not None and (not override or name not in found):
        return held
    return (found[name] or "") if name in found else default


def expanded(value: str, override: bool, found: dict[str, str | None]) -> str:
    out: list[str] = []
    i = 0
    while i < len(value):
        end = value.find("}", i + 2) if value[i : i + 2] == "${" else -1
        name, colon, default = value[i + 2 : max(end, i + 2)].partition(":")
        if end < 0 or (colon != "" and not default.startswith("-")):
            out.append(value[i])
            i += 1
        else:
            out.append(looked_up(name, default[1:], override, found))
            i = end + 1
    return "".join(out)


def is_readable(path: str) -> bool:
    return os.path.exists(path) and not os.path.isdir(path)


def read_values(path: str, interpolate: bool, override: bool) -> dict[str, str | None]:
    text = ""
    if path != "" and is_readable(path):
        with open(path, encoding="utf-8") as file:
            text = file.read()
    found: dict[str, str | None] = {}
    for key, value in pairs(text.removeprefix("\ufeff")):
        found[key] = expanded(value, override, found) if interpolate and value is not None else value
    return found


def find_dotenv(
    filename: str = ".env", raise_error_if_not_found: bool = False, usecwd: bool = False, *, beside: str = ""
) -> str:
    folder = beside if beside != "" and not usecwd and os.path.isdir(beside) else os.getcwd()
    while True:
        path = os.path.join(folder, filename)
        if is_readable(path):
            return path
        above = os.path.dirname(folder)
        if above == folder:
            break
        folder = above
    if raise_error_if_not_found:
        raise OSError("File not found")
    return ""


def dotenv_values(
    dotenv_path: str | None = None,
    stream: str | None = None,
    verbose: bool = False,
    interpolate: bool = True,
    *,
    beside: str = "",
) -> dict[str, str | None]:
    path = find_dotenv(beside=beside) if dotenv_path is None else dotenv_path
    return read_values(path, interpolate, True)


def load_dotenv(
    dotenv_path: str | None = None,
    stream: str | None = None,
    verbose: bool = False,
    override: bool = False,
    interpolate: bool = True,
    *,
    beside: str = "",
) -> bool:
    if (os.environ.get("PYTHON_DOTENV_DISABLED") or "").casefold() in DISABLED:
        return False
    path = find_dotenv(beside=beside) if dotenv_path is None else dotenv_path
    found = read_values(path, interpolate, override)
    for key, value in found.items():
        if value is not None and (override or key not in os.environ):
            ttw__native_fs_setenv(key, value)
    return len(found) > 0


__all__ = ["dotenv_values", "find_dotenv", "load_dotenv"]
