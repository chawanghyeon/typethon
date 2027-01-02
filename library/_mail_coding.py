from typing import Self

from _digests import encoded
from typethon import inout

__all__ = [
    "BASE64",
    "BLANKS",
    "BODY_BYTES",
    "BODY_WIDTH",
    "HEADER_WIDTH",
    "HEX",
    "Header",
    "HeaderLines",
    "HeaderParseError",
    "HeaderWriteError",
    "MessageError",
    "MessageParseError",
    "MultipartConversionError",
    "NO_LIMIT",
    "PLAIN",
    "QUOTED",
    "QUOTED_CHARSETS",
    "SHORTEST",
    "WORD_FRAME",
    "WORD_SAFE",
    "base64_body",
    "base64_length",
    "base64_word",
    "body_byte",
    "body_kind",
    "charset_name",
    "chosen_kind",
    "encoded_word",
    "ends_apart",
    "feed_lines",
    "framed_word",
    "has_embedded_header",
    "is_context",
    "is_hex",
    "needs_gap",
    "quoted_body",
    "quoted_length",
    "quoted_line",
    "quoted_word",
    "shortest_word",
    "spaced_words",
    "split_words",
    "starts_apart",
    "unquoted_bytes",
    "unquoted_printable",
    "unquoted_word",
    "word_byte",
    "word_kind",
]

PLAIN = 0
QUOTED = 1
BASE64 = 2
SHORTEST = 3
WORD_FRAME = 7
BODY_WIDTH = 76
BODY_BYTES = 57
HEADER_WIDTH = 78
NO_LIMIT = 1000000
BLANKS = " \t"
HEX = "0123456789abcdefABCDEF"
WORD_SAFE = "-!*+/abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
QUOTED_CHARSETS = (
    "iso-8859-1",
    "iso-8859-2",
    "iso-8859-3",
    "iso-8859-4",
    "iso-8859-9",
    "iso-8859-10",
    "iso-8859-13",
    "iso-8859-14",
    "iso-8859-15",
    "iso-8859-16",
    "windows-1252",
)


class MessageError(Exception):
    pass


class MessageParseError(MessageError):
    pass


class HeaderParseError(MessageParseError):
    pass


class HeaderWriteError(MessageError):
    pass


class MultipartConversionError(MessageError):
    pass


def charset_name(charset: str) -> str:
    name = charset.lower()
    if name == "ascii":
        return "us-ascii"
    if name in ("latin-1", "latin_1"):
        return "iso-8859-1"
    return name


def word_kind(charset: str) -> int:
    if charset == "us-ascii":
        return PLAIN
    return QUOTED if charset in QUOTED_CHARSETS else SHORTEST


def body_kind(charset: str) -> int:
    if charset == "us-ascii":
        return PLAIN
    return QUOTED if charset in QUOTED_CHARSETS else BASE64


def word_byte(byte: int) -> str:
    if byte == 32:
        return "_"
    letter = chr(byte)
    return letter if letter in WORD_SAFE else f"={byte:02X}"


def quoted_word(data: bytes) -> str:
    return "".join([word_byte(byte) for byte in data])


def quoted_length(data: bytes) -> int:
    length = 0
    for byte in data:
        length += len(word_byte(byte))
    return length


def base64_word(data: bytes) -> str:
    return encoded(data).decode("ascii")


def base64_length(size: int) -> int:
    return (size + 2) // 3 * 4


def chosen_kind(data: bytes, charset: str) -> int:
    kind = word_kind(charset)
    if kind != SHORTEST:
        return kind
    return BASE64 if base64_length(len(data)) < quoted_length(data) else QUOTED


def framed_word(data: bytes, charset: str, kind: int) -> str:
    if len(data) == 0:
        return ""
    if kind == BASE64:
        return f"=?{charset}?b?{base64_word(data)}?="
    return f"=?{charset}?q?{quoted_word(data)}?="


def encoded_word(text: str, charset: str) -> str:
    name = charset_name(charset)
    data = text.encode(name)
    kind = chosen_kind(data, name)
    return text if kind == PLAIN else framed_word(data, name, kind)


def shortest_word(text: str, charset: str) -> str:
    data = text.encode(charset)
    if quoted_length(data) - base64_length(len(data)) < 5:
        return f"=?{charset}?q?{quoted_word(data)}?="
    return f"=?{charset}?b?{base64_word(data)}?="


def base64_body(data: bytes) -> str:
    lines: list[str] = []
    for start in range(0, len(data), BODY_BYTES):
        lines.append(base64_word(data[start : start + BODY_BYTES]) + "\n")
    return "".join(lines)


def body_byte(byte: int) -> str:
    letter = chr(byte)
    plain = byte == 9 or byte == 10 or byte == 13 or (32 <= byte < 127 and byte != 61)
    return letter if plain else f"={byte:02X}"


def quoted_line(line: str, out: inout[list[str]], width: int) -> None:
    start = 0
    last = len(line) - 1 - width
    while start <= last:
        stop = start + width - 1
        if line[stop - 2] == "=":
            out.append(line[start : stop - 1])
            start = stop - 2
        elif line[stop - 1] == "=":
            out.append(line[start:stop])
            start = stop - 1
        else:
            out.append(line[start:stop] + "=")
            start = stop
    if not line.endswith((" ", "\t")):
        out.append(line[start:])
        return
    room = start - last
    blank = "=20" if line.endswith(" ") else "=09"
    if room == 2:
        blank = line[len(line) - 1 :] + "=\n"
    elif room < 2:
        blank = "=\n" + blank
    out.append(line[start : len(line) - 1] + blank)


def quoted_body(data: bytes, width: int) -> str:
    if len(data) == 0:
        return ""
    body = "".join([body_byte(byte) for byte in data])
    out: list[str] = []
    for line in body.splitlines():
        quoted_line(line, out, width)
    if body.endswith(("\r", "\n")):
        out.append("")
    return "\n".join(out)


def unquoted_word(encoded: str) -> bytes:
    return unquoted_bytes(encoded.replace("_", " ").encode("latin-1"))


def is_hex(data: bytes) -> bool:
    return len(data) == 2 and chr(data[0]) in HEX and chr(data[1]) in HEX


def unquoted_bytes(data: bytes) -> bytes:
    out: list[bytes] = []
    parts = data.split(b"=")
    out.append(parts[0])
    for part in parts[1:]:
        if is_hex(part[:2]):
            out.append(int(part[:2].decode("ascii"), 16).to_bytes(1, "big"))
            out.append(part[2:])
        else:
            out.append(b"=" + part)
    return b"".join(out)


def unquoted_printable(data: bytes) -> bytes:
    out: list[bytes] = []
    at = 0
    while at < len(data):
        found = data.find(b"=", at)
        mark = len(data) if found < 0 else found
        out.append(data[at:mark])
        after = data[mark + 1 : mark + 3]
        if is_hex(after):
            out.append(int(after.decode("ascii"), 16).to_bytes(1, "big"))
            at = mark + 3
        elif after.startswith((b"\r", b"\n")):
            end = data.find(b"\n", mark + 1)
            at = len(data) if end < 0 else end + 1
        else:
            out.append(b"" if after == b"" else b"=")
            at = mark + 2 if after.startswith(b"=") else mark + 1
    return b"".join(out)


def is_context(text: str) -> bool:
    return text.isspace() or text in ("(", ")", "\\")


def starts_apart(text: str) -> bool:
    return text != "" and is_context(text[:1])


def ends_apart(text: str) -> bool:
    return text != "" and is_context(text[len(text) - 1 :])


def spaced_words(text: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    i = 0
    while i < len(text):
        start = i
        while i < len(text) and text[i] in BLANKS:
            i += 1
        middle = i
        while i < len(text) and text[i] not in BLANKS:
            i += 1
        out.append((text[start:middle], text[middle:i]))
    return out


def has_embedded_header(value: str) -> bool:
    at = value.find("\n")
    while at >= 0:
        end = at + 1
        while end < len(value) and value[end] not in BLANKS:
            end += 1
        if value.find(":", at + 2, end) >= 0:
            return True
        at = value.find("\n", at + 1)
    return False


class HeaderLines:
    def __init__(self, used: int, limit: int, gap: str, splitchars: str) -> None:
        self.used: int = used
        self.limit: int = limit
        self.gap: str = gap
        self.splitchars: str = splitchars
        self.lines: list[str] = []
        self.parts: list[tuple[str, str]] = []
        self.width: int = used

    def push(self: inout[Self], space: str, text: str) -> None:
        self.parts.append((space, text))
        self.width += len(space) + len(text)

    def last(self: inout[Self]) -> tuple[str, str]:
        if len(self.parts) == 0:
            return ("", "")
        space, text = self.parts.pop()
        self.width -= len(space) + len(text)
        return (space, text)

    def current(self) -> str:
        return "".join([space + text for space, text in self.parts])

    def restart(self: inout[Self]) -> None:
        self.parts = []
        self.used = 0
        self.width = 0

    def newline(self: inout[Self]) -> None:
        space, text = self.last()
        if space != " " or text != "":
            self.push(space, text)
        if self.width > 0:
            line = self.current()
            if self.used == 0 and line.isspace() and len(self.lines) > 0:
                self.lines[len(self.lines) - 1] += line
            else:
                self.lines.append(line)
        self.restart()

    def splits_before(self, mark: str, i: int) -> bool:
        if mark in BLANKS and self.parts[i][0].startswith(mark):
            return True
        return self.parts[i - 1][1].endswith(mark)

    def split_place(self) -> int:
        for mark in self.splitchars:
            for i in range(len(self.parts) - 1, 0, -1):
                if self.splits_before(mark, i):
                    return i
        return 0

    def add(self: inout[Self], space: str, text: str) -> None:
        self.push(space, text)
        if self.width <= self.limit:
            return
        at = self.split_place()
        if at > 0:
            rest = self.parts[at:]
            self.lines.append("".join([before + part for before, part in self.parts[:at]]))
            self.restart()
            for before, part in rest:
                self.push(before, part)
            return
        before, part = self.last()
        if self.used > 0:
            self.newline()
            if before == "":
                before = " "
        self.push(before, part)

    def feed(self: inout[Self], space: str, text: str, charset: str) -> None:
        if word_kind(charset) == PLAIN:
            for before, part in spaced_words(space + text):
                self.add(before, part)
            return
        words = split_words(text, charset, self.limit - self.width, self.limit - len(self.gap))
        if words[0] != "" or text == "":
            self.add(space, words[0])
        if len(words) == 1:
            return
        self.newline()
        gap = self.gap
        self.push(gap, words[len(words) - 1])
        for word in words[1 : len(words) - 1]:
            self.lines.append(gap + word)

    def text(self: inout[Self], linesep: str) -> str:
        self.newline()
        return linesep.join(self.lines)


def split_words(text: str, charset: str, first: int, later: int) -> list[str]:
    whole = text.encode(charset)
    kind = chosen_kind(whole, charset)
    frame = len(charset) + WORD_FRAME
    room = first - frame
    out: list[str] = []
    held: list[bytes] = []
    size = 0
    quoted = 0
    for letter in text:
        data = letter.encode(charset)
        length = base64_length(size + len(data)) if kind == BASE64 else quoted + quoted_length(data)
        if length > room:
            out.append(framed_word(b"".join(held), charset, kind))
            held = []
            size = 0
            quoted = 0
            room = later - frame
        held.append(data)
        size += len(data)
        quoted += quoted_length(data)
    out.append(framed_word(b"".join(held), charset, kind))
    return out


class Header:
    def __init__(
        self,
        s: str | bytes | None = None,
        charset: str | None = None,
        maxlinelen: int | None = None,
        header_name: str | None = None,
        continuation_ws: str = " ",
    ) -> None:
        self._charset: str = "us-ascii" if charset is None else charset_name(charset)
        self._gap: str = continuation_ws
        self._width: int = HEADER_WIDTH if maxlinelen is None else maxlinelen
        self._used: int = 0 if header_name is None else len(header_name) + 2
        self._chunks: list[tuple[str, str]] = []
        if s is not None:
            self.append(s)

    @inner
    def _copied(self) -> Header:
        made = Header(None, self._charset, self._width, None, self._gap)
        made._used = self._used
        for text, charset in self._chunks:
            made._chunks.append((text, charset))
        return made

    def append(self: inout[Self], s: str | bytes, charset: str | None = None) -> None:
        name = self._charset if charset is None else charset_name(charset)
        text = s if isinstance(s, str) else s.decode(name)
        if name == "us-ascii":
            self._chunks.append((text, "us-ascii" if text.isascii() else "utf-8"))
            return
        text.encode(name)
        self._chunks.append((text, name))

    @inner
    def _joined(self) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        for text, charset in self._chunks:
            last = len(out) - 1
            if last >= 0 and out[last][1] == charset:
                before = out[last][0]
                out[last] = (before + " " + text, charset)
            else:
                out.append((text, charset))
        return out

    def __str__(self) -> str:
        out: list[str] = []
        before = "us-ascii"
        apart = False
        for text, charset in self._joined():
            now = charset
            if len(out) > 0:
                if before != "us-ascii":
                    if now == "us-ascii" and not starts_apart(text):
                        out.append(" ")
                elif now != "us-ascii" and not apart:
                    out.append(" ")
            apart = ends_apart(text)
            before = now
            out.append(text)
        return "".join(out)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Header):
            return str(self) == str(other)
        return False

    def encode(self, splitchars: str = ";, \t", maxlinelen: int | None = None, linesep: str = "\n") -> str:
        limit = self._width if maxlinelen is None else maxlinelen
        out = HeaderLines(self._used, NO_LIMIT if limit == 0 else limit, self._gap, splitchars)
        before = "us-ascii"
        first = True
        apart = False
        for text, charset in self._joined():
            if not first and needs_gap(before, charset, starts_apart(text), apart):
                out.push(" ", "")
            first = False
            apart = ends_apart(text)
            before = charset
            feed_lines(out, text, charset)
        if not first:
            out.push(" ", "")
        value = out.text(linesep)
        if has_embedded_header(value):
            raise HeaderParseError(f"header value appears to contain an embedded header: {value!r}")
        return value


def needs_gap(before: str, charset: str, opens_apart: bool, apart: bool) -> bool:
    if before != "us-ascii":
        return not opens_apart or charset != "us-ascii"
    return charset != "us-ascii" and not apart


def feed_lines(out: inout[HeaderLines], text: str, charset: str) -> None:
    gap = out.gap
    lines = text.splitlines()
    if len(lines) == 0:
        out.feed("", "", charset)
        return
    out.feed("", lines[0], charset)
    for line in lines[1:]:
        out.newline()
        rest = line.lstrip()
        if charset == "us-ascii":
            out.feed(line[: len(line) - len(rest)], rest, charset)
        else:
            out.feed(gap, " " + rest, charset)
    if len(lines) > 1:
        out.newline()
