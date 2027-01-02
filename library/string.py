from typing import Final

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
__lacks__ = {"Formatter": "write an f-string or `str.format`"}

ascii_lowercase: Final = "abcdefghijklmnopqrstuvwxyz"
ascii_uppercase: Final = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
ascii_letters: Final = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
digits: Final = "0123456789"
hexdigits: Final = "0123456789abcdefABCDEF"
octdigits: Final = "01234567"
punctuation: Final = "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"
whitespace: Final = " \t\n\r\x0b\x0c"
printable: Final = (
    "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~ \t\n\r\x0b\x0c"
)


def capwords(s: str, sep: str | None = None) -> str:
    return (sep or " ").join([word.capitalize() for word in s.split(sep)])


class Mark:
    def __init__(self, kind: str, name: str, end: int) -> None:
        self.kind: str = kind
        self.name: str = name
        self.end: int = end


def name_end(text: str, start: int) -> int:
    end = start
    while end < len(text) and text[end].isascii() and (text[end].isalnum() or text[end] == "_"):
        end += 1
    return start if end > start and text[start].isdigit() else end


def mark_at(template: str, at: int) -> Mark:
    after = at + 1
    if template.startswith("$", after):
        return Mark("escaped", "", after + 1)
    end = name_end(template, after)
    if end > after:
        return Mark("named", template[after:end], end)
    if template.startswith("{", after):
        end = name_end(template, after + 1)
        if end > after + 1 and template.startswith("}", end):
            return Mark("named", template[after + 1 : end], end + 1)
    return Mark("invalid", "", after)


def place_of(template: str, upto: int) -> str:
    lines = template[:upto].splitlines(keepends=True)
    if not lines:
        return "line 1, col 1"
    return f"line {len(lines)}, col {len(lines[-1])}"


class Template:
    template: str

    def __init__(self, template: str) -> None:
        self.template = template

    @inner
    def marks(self) -> list[Mark]:
        found: list[Mark] = []
        at = self.template.find("$")
        while at >= 0:
            mark = mark_at(self.template, at)
            at = self.template.find("$", mark.end)
            found.append(mark)
        return found

    @inner
    def filled(self, values: dict[str, str], strict: bool) -> str:
        out: list[str] = []
        done = 0
        for mark in self.marks():
            at = self.template.index("$", done)
            out.append(self.template[done:at])
            value = "$" if mark.kind == "escaped" else values.get(mark.name)
            if value is not None and mark.kind != "invalid":
                out.append(value)
            elif not strict:
                out.append(self.template[at : mark.end])
            elif mark.kind == "named":
                raise KeyError(mark.name)
            else:
                raise ValueError("Invalid placeholder in string: " + place_of(self.template, mark.end))
            done = mark.end
        return "".join(out) + self.template[done:]

    def substitute[T, U](self, mapping: dict[str, T] | None = None, /, **kwds: U) -> str:
        return self.filled(joined(mapping, kwds), True)

    def safe_substitute[T, U](self, mapping: dict[str, T] | None = None, /, **kwds: U) -> str:
        return self.filled(joined(mapping, kwds), False)

    def get_identifiers(self) -> list[str]:
        return list(dict.fromkeys([mark.name for mark in self.marks() if mark.kind == "named"]))

    def is_valid(self) -> bool:
        return all(mark.kind != "invalid" for mark in self.marks())


def joined[T, U](mapping: dict[str, T] | None, kwds: dict[str, U]) -> dict[str, str]:
    values: dict[str, str] = {}
    if mapping is not None:
        for name, value in mapping.items():
            values[name] = str(value)
    for word, given in kwds.items():
        values[word] = str(given)
    return values
