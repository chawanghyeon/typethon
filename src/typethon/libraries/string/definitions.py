from __future__ import annotations

from typing import Final

LINE_ENDS: Final = "\n\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029"

ascii_lowercase: Final = "abcdefghijklmnopqrstuvwxyz"
ascii_uppercase: Final = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
ascii_letters: Final = ascii_lowercase + ascii_uppercase
digits: Final = "0123456789"
hexdigits: Final = digits + "abcdefABCDEF"
octdigits: Final = "01234567"
punctuation: Final = "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"
whitespace: Final = " \t\n\r\x0b\x0c"
printable: Final = digits + ascii_letters + punctuation + whitespace


def capwords(s: str, sep: str | None = None) -> str:
    return (sep or " ").join([word.capitalize() for word in s.split(sep)])


def ident_end(text: str, start: int) -> int:
    if start >= len(text) or not (text[start] == "_" or (text[start].isascii() and text[start].isalpha())):
        return start
    end = start + 1
    while end < len(text) and (text[end] == "_" or (text[end].isascii() and text[end].isalnum())):
        end += 1
    return end


def parse(template: str, at: int) -> tuple[str, str, int]:
    after = at + 1
    if after < len(template) and template[after] == "$":
        return "escaped", "", after + 1
    end = ident_end(template, after)
    if end > after:
        return "named", template[after:end], end
    if after < len(template) and template[after] == "{":
        stop = ident_end(template, after + 1)
        if stop > after + 1 and stop < len(template) and template[stop] == "}":
            return "named", template[after + 1 : stop], stop + 1
    return "invalid", "", after


def segment_end(text: str, start: int) -> int:
    end = start
    while end < len(text) and text[end] not in LINE_ENDS:
        end += 1
    if end < len(text):
        both = text[end] == "\r" and end + 1 < len(text) and text[end + 1] == "\n"
        end += 2 if both else 1
    return end


def invalid_message(template: str, upto: int) -> str:
    lineno = 0
    last = 0
    pos = 0
    while pos < upto:
        last = pos
        lineno += 1
        pos = segment_end(template[:upto], pos)
    if lineno == 0:
        return "Invalid placeholder in string: line 1, col 1"
    return f"Invalid placeholder in string: line {lineno}, col {upto - last}"


def merge_values(mapping: dict[str, str] | None, kwds: dict[str, str]) -> dict[str, str]:
    values: dict[str, str] = {}
    if mapping is not None:
        for key in mapping:
            values[key] = mapping[key]
    for key in kwds:
        values[key] = kwds[key]
    return values


def expand(template: str, values: dict[str, str], strict: bool) -> str:
    out: list[str] = []
    i = 0
    while i < len(template):
        j = template.find("$", i)
        if j < 0:
            out.append(template[i:])
            break
        out.append(template[i:j])
        kind, name, end = parse(template, j)
        if kind == "escaped":
            out.append("$")
        elif kind == "named":
            value = values.get(name)
            if value is not None:
                out.append(value)
            elif strict:
                raise KeyError(name)
            else:
                out.append(template[j:end])
        elif strict:
            raise ValueError(invalid_message(template, end))
        else:
            out.append("$")
        i = end
    return "".join(out)


def placeholders(template: str) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    at = template.find("$")
    while at >= 0:
        kind, name, end = parse(template, at)
        found.append((kind, name))
        at = template.find("$", end)
    return found


class Template:
    def __init__(self, template: str) -> None:
        self.template: str = template

    def substitute(self, mapping: dict[str, str] | None = None, /, **kwds: str) -> str:
        return expand(self.template, merge_values(mapping, kwds), True)

    def safe_substitute(self, mapping: dict[str, str] | None = None, /, **kwds: str) -> str:
        return expand(self.template, merge_values(mapping, kwds), False)

    def get_identifiers(self) -> list[str]:
        ids: list[str] = []
        for kind, name in placeholders(self.template):
            if kind == "named" and name not in ids:
                ids.append(name)
        return ids

    def is_valid(self) -> bool:
        return all(kind != "invalid" for kind, _ in placeholders(self.template))


__all__ = [
    "Template",
    "ascii_letters",
    "ascii_lowercase",
    "ascii_uppercase",
    "capwords",
    "digits",
    "hexdigits",
    "octdigits",
    "printable",
    "punctuation",
    "whitespace",
]
