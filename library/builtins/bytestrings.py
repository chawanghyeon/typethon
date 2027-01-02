from typing import Self

from typethon import inout

__all__ = ["UnicodeDecodeError", "UnicodeEncodeError", "UnicodeTranslateError", "bytes"]


def bytes_first(whole: str, part: str, start: int, stop: int) -> int: ...


def bytes_last(whole: str, part: str, start: int, stop: int) -> int: ...


def bytes_count(whole: str, part: str) -> int: ...


def bytes_cut(whole: str, start: int, count: int, step: int) -> str: ...


def bytes_replaced(whole: str, old: str, count: int, new: str) -> str: ...


def bytes_stripped(whole: str, among: str, how: int) -> str: ...


def bytes_quoted(whole: str) -> str: ...


def bytes_text(whole: str, start: int, stop: int) -> str: ...


def utf8_good(whole: str, start: int) -> int: ...


def utf8_wrong(whole: str, start: int) -> int: ...


def bytes_is(whole: str, how: int) -> bool: ...


@counted
class bytes:
    def __init__(self, held: str = "") -> None:
        self.held: str = held

    def __len__(self) -> int:
        return raw_text_bytes(self.held)

    def __bytes__(self) -> bytes:
        return self

    @inner
    def spots(self) -> int:
        return raw_text_bytes(self.held)

    @inner
    def next_spot(self, at: int) -> int:
        return at + 1 if at + 1 < raw_text_bytes(self.held) else -1

    @inner
    def at_spot(self, at: int) -> int:
        return raw_text_byte(self.held, at)

    def __getitem__(self, at: int) -> int:
        size = raw_text_bytes(self.held)
        place = at + size if at < 0 else at
        if place < 0 or place >= size:
            raise IndexError("index out of range")
        return raw_text_byte(self.held, place)

    @inner
    def __slice__(self, start: int | None, stop: int | None, step: int | None) -> bytes:
        size = raw_text_bytes(self.held)
        by = slice_step(step)
        at = slice_start(start, by, size)
        return self.cut(at, slice_count(at, slice_stop(stop, by, size), by), by)

    @inner
    def cut(self, start: int, count: int, step: int = 1) -> bytes:
        if count == raw_text_bytes(self.held) and step == 1:
            return self
        return bytes(bytes_cut(self.held, start, count, step))

    def __contains__(self, part: int | bytes) -> bool:
        return self.find(part) >= 0

    def __add__(self, other: bytes) -> bytes:
        return bytes(str_add(self.held, other.held))

    @inner
    def add_3(self, b: bytes, c: bytes) -> bytes:
        return bytes(str_add_3(self.held, b.held, c.held))

    @inner
    def add_4(self, b: bytes, c: bytes, d: bytes) -> bytes:
        return bytes(str_add_4(self.held, b.held, c.held, d.held))

    def __mul__(self, count: int) -> bytes:
        return bytes(str_times(self.held, count))

    def __rmul__(self, count: int) -> bytes:
        return self * count

    def __eq__(self, other: bytes) -> bool:
        return same_text(self.held, other.held)

    def __lt__(self, other: bytes) -> bool:
        return text_order(self.held, other.held) < 0

    def __le__(self, other: bytes) -> bool:
        return text_order(self.held, other.held) <= 0

    def __gt__(self, other: bytes) -> bool:
        return text_order(self.held, other.held) > 0

    def __ge__(self, other: bytes) -> bool:
        return text_order(self.held, other.held) >= 0

    def __hash__(self) -> int:
        return hash_str(self.held)

    @inner
    def __show__(self, out: inout[TextMaker]) -> None:
        out.add(bytes_quoted(self.held))

    def find(self, part: int | bytes, start: int | None = None, stop: int | None = None) -> int:
        size = raw_text_bytes(self.held)
        first = 0 if start is None else start
        last = size if stop is None else stop
        return bytes_first(self.held, part_held(part), first, last)

    def rfind(self, part: int | bytes, start: int | None = None, stop: int | None = None) -> int:
        size = raw_text_bytes(self.held)
        first = 0 if start is None else start
        last = size if stop is None else stop
        return bytes_last(self.held, part_held(part), first, last)

    def index(self, part: int | bytes, start: int | None = None, stop: int | None = None) -> int:
        at = self.find(part, start, stop)
        if at < 0:
            raise ValueError("subsection not found")
        return at

    def rindex(self, part: int | bytes, start: int | None = None, stop: int | None = None) -> int:
        at = self.rfind(part, start, stop)
        if at < 0:
            raise ValueError("subsection not found")
        return at

    def count(self, part: int | bytes, start: int | None = None, stop: int | None = None) -> int:
        if start is None and stop is None:
            return bytes_count(self.held, part_held(part))
        size = raw_text_bytes(self.held)
        first = slice_start(start, 1, size) if start is None or start <= size else size + 1
        last = slice_stop(stop, 1, size)
        return bytes_count(bytes_cut(self.held, first, last - first, 1), part_held(part)) if first <= last else 0

    def replace(self, old: bytes, new: bytes, count: int = -1) -> bytes:
        return bytes(bytes_replaced(self.held, old.held, count, new.held))

    @inner
    def stands(self, parts: bytes | tuple[bytes, ...], start: int | None, stop: int | None, last: bool) -> bool:
        size = raw_text_bytes(self.held)
        first = 0 if start is None else start
        end = size if stop is None else stop
        first = max(first + size, 0) if first < 0 else first
        end = max(end + size, 0) if end < 0 else min(end, size)
        if first > end:
            return False
        if isinstance(parts, bytes):
            return stands_at(self.held, parts.held, first, end, last)
        for part in parts:
            if stands_at(self.held, part.held, first, end, last):
                return True
        return False

    def startswith(self, part: bytes | tuple[bytes, ...], start: int | None = None, stop: int | None = None) -> bool:
        return self.stands(part, start, stop, False)

    def endswith(self, part: bytes | tuple[bytes, ...], start: int | None = None, stop: int | None = None) -> bool:
        return self.stands(part, start, stop, True)

    @inner
    def only_byte(self) -> int:
        if len(self) != 1:
            raise TypeError(f"ord() expected a character, but string of length {len(self)} found")
        return self[0]

    def removeprefix(self, part: bytes) -> bytes:
        return self.cut(len(part), len(self) - len(part)) if self.startswith(part) else self

    def removesuffix(self, part: bytes) -> bytes:
        return self.cut(0, len(self) - len(part)) if self.endswith(part) else self

    @inner
    def stripped(self, among: bytes | None, how: int) -> bytes:
        if among is None:
            return bytes(bytes_stripped(self.held, " \t\n\r\x0b\x0c", how))
        return bytes(bytes_stripped(self.held, among.held, how))

    def strip(self, among: bytes | None = None) -> bytes:
        return self.stripped(among, 3)

    def lstrip(self, among: bytes | None = None) -> bytes:
        return self.stripped(among, 1)

    def rstrip(self, among: bytes | None = None) -> bytes:
        return self.stripped(among, 2)

    def split(self, sep: bytes | None = None, maxsplit: int = -1) -> list[bytes]:
        if sep is None:
            return self.fields(maxsplit)
        if len(sep) == 0:
            raise ValueError("empty separator")
        made: list[bytes] = []
        start = 0
        while len(made) != maxsplit:
            at = self.find(sep, start)
            if at < 0:
                break
            made.append(self.cut(start, at - start))
            start = at + len(sep)
        made.append(self.cut(start, len(self) - start))
        return made

    @inner
    def fields(self, most: int) -> list[bytes]:
        made: list[bytes] = []
        size = len(self)
        at = 0
        while True:
            while at < size and is_blank(raw_text_byte(self.held, at)):
                at += 1
            if at == size:
                return made
            if len(made) == most:
                made.append(self.cut(at, size - at).rstrip() if most == 0 else self.cut(at, size - at))
                return made
            start = at
            while at < size and not is_blank(raw_text_byte(self.held, at)):
                at += 1
            made.append(self.cut(start, at - start))

    def rsplit(self, sep: bytes | None = None, maxsplit: int = -1) -> list[bytes]:
        if maxsplit < 0:
            return self.split(sep)
        made: list[bytes] = []
        if sep is None:
            left = self.rstrip()
            while len(left) > 0 and len(made) < maxsplit:
                at = len(left)
                while at > 0 and not is_blank(raw_text_byte(left.held, at - 1)):
                    at -= 1
                made.append(left.cut(at, len(left) - at))
                left = left.cut(0, at).rstrip()
            if len(left) > 0:
                made.append(left)
            made.reverse()
            return made
        if len(sep) == 0:
            raise ValueError("empty separator")
        stop = len(self)
        while len(made) < maxsplit:
            at = self.rfind(sep, 0, stop)
            if at < 0:
                break
            made.append(self.cut(at + len(sep), stop - at - len(sep)))
            stop = at
        made.append(self.cut(0, stop))
        made.reverse()
        return made

    def splitlines(self, keepends: bool = False) -> list[bytes]:
        made: list[bytes] = []
        size = len(self)
        start = 0
        at = 0
        while at < size:
            byte = raw_text_byte(self.held, at)
            if byte != 10 and byte != 13:
                at += 1
                continue
            end = at + 1
            if byte == 13 and end < size and raw_text_byte(self.held, end) == 10:
                end += 1
            made.append(self.cut(start, (end if keepends else at) - start))
            start = end
            at = end
        if start < size:
            made.append(self.cut(start, size - start))
        return made

    def partition(self, sep: bytes) -> tuple[bytes, bytes, bytes]:
        if len(sep) == 0:
            raise ValueError("empty separator")
        at = self.find(sep)
        if at < 0:
            return self, bytes(), bytes()
        after = at + len(sep)
        return self.cut(0, at), sep, self.cut(after, len(self) - after)

    def rpartition(self, sep: bytes) -> tuple[bytes, bytes, bytes]:
        if len(sep) == 0:
            raise ValueError("empty separator")
        at = self.rfind(sep)
        if at < 0:
            return bytes(), bytes(), self
        after = at + len(sep)
        return self.cut(0, at), sep, self.cut(after, len(self) - after)

    def join(self, parts: list[bytes]) -> bytes:
        size = 0
        for part in parts:
            size += len(part) + len(self)
        maker = TextMaker()
        maker.reserve(size)
        is_first = True
        for part in parts:
            if not is_first:
                maker.add(self.held)
            is_first = False
            maker.add(part.held)
        return bytes(maker.done())

    @inner
    def mapped(self, how: int) -> bytes:
        maker = TextMaker()
        maker.reserve(len(self))
        before = 32
        for byte in self:
            is_upper = 65 <= byte <= 90
            is_lower = 97 <= byte <= 122
            follows = 65 <= before <= 90 or 97 <= before <= 122
            wants_upper = how == 1 or (how == 3 and is_lower) or (how == 4 and not follows) or how == 5
            before = byte
            if how == 5:
                how = 2
            maker.add_byte(byte - 32 if is_lower and wants_upper else byte + 32 if is_upper and not wants_upper else byte)
        return bytes(maker.done())

    def upper(self) -> bytes:
        return self.mapped(1)

    def lower(self) -> bytes:
        return self.mapped(2)

    def swapcase(self) -> bytes:
        return self.mapped(3)

    def title(self) -> bytes:
        return self.mapped(4)

    def capitalize(self) -> bytes:
        return self.mapped(5)

    def isalpha(self) -> bool:
        return bytes_is(self.held, 0)

    def isdigit(self) -> bool:
        return bytes_is(self.held, 1)

    def isalnum(self) -> bool:
        return bytes_is(self.held, 2)

    def isspace(self) -> bool:
        return bytes_is(self.held, 3)

    def islower(self) -> bool:
        return bytes_is(self.held, 4)

    def isupper(self) -> bool:
        return bytes_is(self.held, 5)

    def isascii(self) -> bool:
        return bytes_is(self.held, 6)

    def istitle(self) -> bool:
        return bytes_is(self.held, 7)

    @inner
    def padded(self, before: int, after: int, fill: bytes, name: str) -> bytes:
        if len(fill) != 1:
            raise TypeError(f"{name}() argument 2 must be a byte string of length 1, not bytes")
        return fill * before + self + fill * after

    def ljust(self, width: int, fill: bytes = b" ") -> bytes:
        return self.padded(0, max(width - len(self), 0), fill, "ljust")

    def rjust(self, width: int, fill: bytes = b" ") -> bytes:
        return self.padded(max(width - len(self), 0), 0, fill, "rjust")

    def center(self, width: int, fill: bytes = b" ") -> bytes:
        more = max(width - len(self), 0)
        left = more // 2 + (more & width & 1)
        return self.padded(left, more - left, fill, "center")

    def zfill(self, width: int) -> bytes:
        more = max(width - len(self), 0)
        if more > 0 and len(self) > 0 and raw_text_byte(self.held, 0) in (43, 45):
            return self.cut(0, 1) + b"0" * more + self.cut(1, len(self) - 1)
        return b"0" * more + self

    def expandtabs(self, tabsize: int = 8) -> bytes:
        maker = TextMaker()
        column = 0
        for byte in self:
            if byte != 9:
                maker.add_byte(byte)
                column = 0 if byte == 10 or byte == 13 else column + 1
                continue
            more = tabsize - column % tabsize if tabsize > 0 else 0
            column += more
            for _ in range(more):
                maker.add_byte(32)
        return bytes(maker.done())

    def translate(self, table: bytes | None, delete: bytes = b"") -> bytes:
        maker = TextMaker()
        if table is not None and len(table) != 256:
            raise ValueError("translation table must be 256 characters long")
        for byte in self:
            if len(delete) == 0 or byte not in delete:
                maker.add_byte(byte if table is None else raw_text_byte(table.held, byte))
        return bytes(maker.done())

    @staticmethod
    def maketrans(old: bytes, new: bytes) -> bytes:
        if len(old) != len(new):
            raise ValueError("maketrans arguments must have same length")
        table = list(range(256))
        for at in range(len(old)):
            table[old[at]] = new[at]
        return bytes_from(table, "bytes")

    def hex(self, sep: str | bytes = "\0\0", bytes_per_sep: int = 1) -> str:
        between = sep if isinstance(sep, str) else sep.held
        size = len(self)
        if bytes_per_sep != max(-2147483648, min(bytes_per_sep, 2147483647)):
            raise OverflowError("Python int too large to convert to C int")
        if between == "\0\0":
            between = ""
        elif len(sep) != 1:
            raise ValueError("sep must be length 1.")
        elif not str_isascii(between):
            raise ValueError("sep must be ASCII.")
        maker = TextMaker()
        maker.reserve(size * 3)
        every = abs(bytes_per_sep)
        for at in range(size):
            before = size - at if bytes_per_sep > 0 else at
            if at > 0 and every > 0 and before % every == 0:
                maker.add(between)
            byte = raw_text_byte(self.held, at)
            maker.add_byte(hex_digit(byte // 16))
            maker.add_byte(hex_digit(byte % 16))
        return maker.done()

    @staticmethod
    def fromhex(text: str) -> bytes:
        for place, letter in enumerate(text):
            if not letter.isascii():
                raise ValueError(f"non-hexadecimal number found in fromhex() arg at position {place}")
        maker = TextMaker()
        size = len(text)
        at = 0
        while at < size:
            if text[at] in " \t\n\r\v\f":
                at += 1
                continue
            for place in (at, at + 1):
                if place >= size or hex_value(text[place]) < 0:
                    raise ValueError(f"non-hexadecimal number found in fromhex() arg at position {place}")
            maker.add_byte(hex_value(text[at]) * 16 + hex_value(text[at + 1]))
            at += 2
        return bytes(maker.done())

    def decode(self, encoding: str = "utf-8", errors: str = "strict") -> str:
        codec = codec_of(encoding)
        size = len(self)
        if codec == 0 and utf8_good(self.held, 0) == size or codec == 1 and self.isascii():
            return bytes_text(self.held, 0, size)
        maker = TextMaker()
        at = 0
        while at < size:
            good = self.good_until(codec, at)
            maker.add(bytes_text(self.held, at, good))
            if good == size:
                break
            at = good + 1
            if codec == 2:
                maker.add(chr(raw_text_byte(self.held, good)))
                continue
            wrong = utf8_wrong(self.held, good) if codec == 0 else 1
            at = good + (wrong if wrong > 0 else size - good)
            if errors == "strict":
                raise UnicodeDecodeError(codec_name(codec), self, good, at, self.wrong_reason(codec, good, wrong))
            maker.add(undecoded(self.cut(good, at - good), errors))
        return maker.done()

    @inner
    def good_until(self, codec: int, start: int) -> int:
        if codec == 0:
            return utf8_good(self.held, start)
        at = start
        while at < len(self) and raw_text_byte(self.held, at) < 128:
            at += 1
        return at

    @inner
    def wrong_reason(self, codec: int, at: int, wrong: int) -> str:
        if codec == 1:
            return "ordinal not in range(128)"
        if wrong == 0:
            return "unexpected end of data"
        first = raw_text_byte(self.held, at)
        return "invalid continuation byte" if 194 <= first <= 244 else "invalid start byte"

    @inner
    def is_numeral(self) -> bool:
        for byte in self:
            if byte > 127 or 28 <= byte <= 31:
                return False
        return True

    @inner
    def __int__(self) -> int:
        return self.whole_number(10)

    @inner
    def whole_number(self, base: int) -> int:
        text = self.decode("latin-1")
        is_base = base == 0 or 2 <= base <= 36
        if is_base and (int_state(text, base) == 1 or not self.is_numeral()):
            raise ValueError(f"invalid literal for int() with base {base}: {repr(self)[:200]}")
        return str_to_int(text, base)

    @inner
    def __float__(self) -> float:
        text = self.decode("latin-1")
        if not self.is_numeral() or not is_float(text):
            raise ValueError(f"could not convert string to float: {self!r}")
        return str_to_float(text)


def codec_name(codec: int) -> str:
    return "utf-8" if codec == 0 else "ascii" if codec == 1 else "latin-1"


class UnicodeDecodeError(UnicodeError):
    encoding: str
    object: bytes
    start: int
    end: int
    reason: str

    def __init__(self, encoding: str, object: bytes, start: int, end: int, reason: str) -> None:
        place = f"byte 0x{object[start]:02x} in position {start}"
        if end != start + 1:
            place = f"bytes in position {start}-{end - 1}"
        super().__init__(f"'{encoding}' codec can't decode {place}: {reason}")
        self.encoding = encoding
        self.object = object
        self.start = start
        self.end = end
        self.reason = reason


class UnicodeEncodeError(UnicodeError):
    encoding: str
    object: str
    start: int
    end: int
    reason: str

    def __init__(self, encoding: str, object: str, start: int, end: int, reason: str) -> None:
        place = f"characters in position {start}-{end - 1}"
        if end == start + 1:
            place = f"character {escaped_letter(ord(object[start]), True)} in position {start}"
        super().__init__(f"'{encoding}' codec can't encode {place}: {reason}")
        self.encoding = encoding
        self.object = object
        self.start = start
        self.end = end
        self.reason = reason


class UnicodeTranslateError(UnicodeError):
    object: str
    start: int
    end: int
    reason: str

    def __init__(self, object: str, start: int, end: int, reason: str) -> None:
        place = f"characters in position {start}-{end - 1}"
        if end == start + 1:
            place = f"character {escaped_letter(ord(object[start]), True)} in position {start}"
        super().__init__(f"can't translate {place}: {reason}")
        self.object = object
        self.start = start
        self.end = end
        self.reason = reason


def escaped_letter(code: int, is_quoted: bool) -> str:
    text = f"\\x{code:02x}" if code < 256 else f"\\u{code:04x}" if code < 65536 else f"\\U{code:08x}"
    return f"'{text}'" if is_quoted else text


def part_held(part: int | bytes) -> str:
    if isinstance(part, bytes):
        return part.held
    if part < 0 or part > 255:
        raise ValueError("byte must be in range(0, 256)")
    return one_byte(part).held


def one_byte(byte: int) -> bytes:
    maker = TextMaker()
    maker.add_byte(byte)
    return bytes(maker.done())


def is_blank(byte: int) -> bool:
    return byte == 32 or 9 <= byte <= 13


def hex_digit(value: int) -> int:
    return 48 + value if value < 10 else 87 + value


def hex_value(letter: str) -> int:
    code = ord(letter)
    if 48 <= code <= 57:
        return code - 48
    lower = code | 32
    return lower - 87 if 97 <= lower <= 102 else -1


def codec_of(name: str) -> int:
    if name == "utf-8":
        return 0
    known = name.lower().replace("_", "-").replace(" ", "-")
    if known in ("utf-8", "utf8", "u8", "utf", "cp65001"):
        return 0
    if known in ("ascii", "us-ascii", "646"):
        return 1
    if known in ("latin-1", "latin1", "iso-8859-1", "iso8859-1", "8859", "l1", "latin", "cp819"):
        return 2
    raise LookupError(f"unknown encoding: {name}")


def undecoded(part: bytes, errors: str) -> str:
    if errors == "ignore":
        return ""
    if errors == "replace":
        return "\ufffd"
    if errors != "backslashreplace":
        raise LookupError(f"unknown error handler name '{errors}'")
    maker = TextMaker()
    for byte in part:
        maker.add(f"\\x{byte:02x}")
    return maker.done()


def unencoded(text: str, errors: str) -> str:
    if errors == "ignore":
        return ""
    if errors == "replace":
        return "?" * len(text)
    if errors != "backslashreplace" and errors != "xmlcharrefreplace":
        raise LookupError(f"unknown error handler name '{errors}'")
    maker = TextMaker()
    for letter in text:
        code = ord(letter)
        maker.add(f"&#{code};" if errors == "xmlcharrefreplace" else escaped_letter(code, False))
    return maker.done()


def str_encode(text: str, encoding: str = "utf-8", errors: str = "strict") -> bytes:
    codec = codec_of(encoding)
    if codec == 0 or str_isascii(text):
        return bytes(text)
    most = 128 if codec == 1 else 256
    maker = TextMaker()
    letters = [ord(letter) for letter in text]
    at = 0
    while at < len(letters):
        if letters[at] < most:
            maker.add_byte(letters[at])
            at += 1
            continue
        end = at + 1
        while end < len(letters) and letters[end] >= most:
            end += 1
        if errors in ("strict", "surrogateescape", "surrogatepass"):
            raise UnicodeEncodeError(codec_name(codec), text, at, end, f"ordinal not in range({most})")
        maker.add(unencoded(text[at:end], errors))
        at = end
    return bytes(maker.done())


def bytes_zeros(count: int) -> bytes:
    if count < 0:
        raise ValueError("negative count")
    return bytes(str_times("\x00", count))


def bytes_from(items: list[int], kind: str) -> bytes:
    count = len(items)
    if count == 0:
        return bytes()
    made = raw_text_new(count)
    for at in range(count):
        item = items[at]
        if item < 0 or item > 255:
            raise ValueError(f"{kind} must be in range(0, 256)")
        raw_text_put(made, at, item)
    return bytes(raw_text_end(made, count, count))
