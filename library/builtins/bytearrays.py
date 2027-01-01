from typing import Self

from typethon import inout

__all__ = ["bytearray"]


class bytearray:
    def __init__(self) -> None:
        self.text: str = ""
        self.size: int = 0
        self.room: int = 0

    @inner
    def __copy__(self) -> bytearray:
        return bytearray_of(self.seen())

    def copy(self) -> bytearray:
        return bytearray_of(self.seen())

    def __len__(self) -> int:
        return self.size

    def __bytes__(self) -> bytes:
        return bytes(bytes_new(self.seen().held, 0, self.size))

    @inner
    def seen(self) -> bytes:
        return bytes(raw_text_end(self.text, self.size, self.size)) if self.size > 0 else bytes()

    @inner
    def reserve(self: inout[Self], wanted: int) -> None:
        if wanted <= self.room:
            return
        room = max(wanted, self.room * 2, 16)
        fresh = raw_text_new(room)
        raw_text_fill(fresh, 0, self.text, 0, self.size)
        self.text = fresh
        self.room = room

    @inner
    def spots(self) -> int:
        return self.size

    @inner
    def next_spot(self, at: int) -> int:
        return at + 1 if at + 1 < self.size else -1

    @inner
    def at_spot(self, at: int) -> int:
        return raw_text_byte(self.text, at)

    @inner
    def place_of(self, at: int, text: str) -> int:
        place = at + self.size if at < 0 else at
        if place < 0 or place >= self.size:
            raise IndexError(text)
        return place

    def __getitem__(self, at: int) -> int:
        return raw_text_byte(self.text, self.place_of(at, "bytearray index out of range"))

    def __setitem__(self: inout[Self], at: int, byte: int) -> None:
        item = checked_byte(byte)
        raw_text_put(self.text, self.place_of(at, "bytearray index out of range"), item)

    def __delitem__(self: inout[Self], at: int) -> None:
        self.close(self.place_of(at, "bytearray index out of range"), 1)

    @inner
    def close(self: inout[Self], at: int, count: int) -> None:
        if at + count < self.size:
            self.replace_part(at, count, bytes())
        else:
            self.size = at

    @inner
    def replace_part(self: inout[Self], at: int, count: int, part: bytes) -> None:
        more = len(part)
        size = self.size - count + more
        if more == count:
            raw_text_fill(self.text, at, part.held, 0, more)
            return
        room = max(size, min(self.room, size * 2), 16)
        fresh = raw_text_new(room)
        raw_text_fill(fresh, 0, self.text, 0, at)
        raw_text_fill(fresh, at, part.held, 0, more)
        raw_text_fill(fresh, at + more, self.text, at + count, self.size - at - count)
        self.text = fresh
        self.room = room
        self.size = size

    @inner
    def __slice__(self, start: int | None, stop: int | None, step: int | None) -> bytearray:
        return bytearray_of(self.seen()[start:stop:step])

    @inner
    def __delslice__(self: inout[Self], start: int | None, stop: int | None, step: int | None) -> None:
        by = slice_step(step)
        at = slice_start(start, by, self.size)
        count = slice_count(at, slice_stop(stop, by, self.size), by)
        if by == 1:
            self.close(at, count)
            return
        if by < 0:
            at = at + (count - 1) * by
            by = -by
        left = at
        for place in range(at, self.size):
            if (place - at) % by != 0 or (place - at) // by >= count:
                raw_text_put(self.text, left, raw_text_byte(self.text, place))
                left += 1
        self.size -= count

    @inner
    def set_bytes(self: inout[Self], start: int | None, stop: int | None, step: int | None, part: bytes) -> None:
        by = slice_step(step)
        at = slice_start(start, by, self.size)
        end = slice_stop(stop, by, self.size)
        if by == 1:
            self.replace_part(at, max(end - at, 0), part)
            return
        if len(part) == 0:
            self.__delslice__(start, stop, step)
            return
        count = slice_count(at, end, by)
        if len(part) != count:
            raise ValueError(f"attempt to assign bytes of size {len(part)} to extended slice of size {count}")
        for number in range(count):
            raw_text_put(self.text, at + number * by, part[number])

    def append(self: inout[Self], byte: int) -> None:
        item = checked_byte(byte)
        self.reserve(self.size + 1)
        raw_text_put(self.text, self.size, item)
        self.size += 1

    @inner
    def add_bytes(self: inout[Self], part: bytes) -> None:
        more = len(part)
        self.reserve(self.size + more)
        raw_text_fill(self.text, self.size, part.held, 0, more)
        self.size += more

    def insert(self: inout[Self], at: int, byte: int) -> None:
        item = checked_byte(byte)
        place = max(at + self.size, 0) if at < 0 else min(at, self.size)
        self.replace_part(place, 0, one_byte(item))

    def pop(self: inout[Self], at: int = -1) -> int:
        if self.size == 0:
            raise IndexError("pop from empty bytearray")
        place = self.place_of(at, "pop index out of range")
        byte = raw_text_byte(self.text, place)
        self.close(place, 1)
        return byte

    def remove(self: inout[Self], byte: int) -> None:
        place = self.seen().find(byte)
        if place < 0:
            raise ValueError("value not found in bytearray")
        self.close(place, 1)

    def clear(self: inout[Self]) -> None:
        self.text = ""
        self.size = 0
        self.room = 0

    def reverse(self: inout[Self]) -> None:
        high = self.size - 1
        for low in range(self.size // 2):
            byte = raw_text_byte(self.text, low)
            raw_text_put(self.text, low, raw_text_byte(self.text, high - low))
            raw_text_put(self.text, high - low, byte)

    def __contains__(self, part: int | bytes | bytearray) -> bool:
        return self.find(part) >= 0

    def __add__(self, other: bytes | bytearray) -> bytearray:
        made = bytearray()
        part = bytes_seen(other)
        made.reserve(self.size + len(part))
        made.add_bytes(self.seen())
        made.add_bytes(part)
        return made

    def __radd__(self, other: bytes) -> bytes:
        return other + self.seen()

    def __iadd__(self: inout[Self], other: bytes | bytearray) -> None:
        self.add_bytes(bytes_seen(other))

    def __mul__(self, count: int) -> bytearray:
        return bytearray_of(self.seen() * count)

    def __rmul__(self, count: int) -> bytearray:
        return self * count

    def __imul__(self: inout[Self], count: int) -> None:
        part = self.__bytes__()
        self.size = 0
        for _ in range(count):
            self.add_bytes(part)

    def __eq__(self, other: bytes | bytearray) -> bool:
        return self.seen() == bytes_seen(other)

    def __lt__(self, other: bytes | bytearray) -> bool:
        return self.seen() < bytes_seen(other)

    def __le__(self, other: bytes | bytearray) -> bool:
        return self.seen() <= bytes_seen(other)

    def __gt__(self, other: bytes | bytearray) -> bool:
        return self.seen() > bytes_seen(other)

    def __ge__(self, other: bytes | bytearray) -> bool:
        return self.seen() >= bytes_seen(other)

    @inner
    def __show__(self, out: inout[TextMaker]) -> None:
        shown = repr(self.seen())
        out.add("bytearray(")
        out.add(shown.replace("'", "\\'") if shown[1] == '"' else shown)
        out.add(")")

    def find(self, part: int | bytes | bytearray, start: int | None = None, stop: int | None = None) -> int:
        return self.seen().find(part_seen(part), start, stop)

    def rfind(self, part: int | bytes | bytearray, start: int | None = None, stop: int | None = None) -> int:
        return self.seen().rfind(part_seen(part), start, stop)

    def index(self, part: int | bytes | bytearray, start: int | None = None, stop: int | None = None) -> int:
        return self.seen().index(part_seen(part), start, stop)

    def rindex(self, part: int | bytes | bytearray, start: int | None = None, stop: int | None = None) -> int:
        return self.seen().rindex(part_seen(part), start, stop)

    def count(self, part: int | bytes | bytearray, start: int | None = None, stop: int | None = None) -> int:
        return self.seen().count(part_seen(part), start, stop)

    def replace(self, old: bytes | bytearray, new: bytes | bytearray, count: int = -1) -> bytearray:
        return bytearray_of(self.seen().replace(bytes_seen(old), bytes_seen(new), count))

    def startswith(self, part: bytes | tuple[bytes, ...], start: int | None = None, stop: int | None = None) -> bool:
        return self.seen().startswith(part, start, stop)

    def endswith(self, part: bytes | tuple[bytes, ...], start: int | None = None, stop: int | None = None) -> bool:
        return self.seen().endswith(part, start, stop)

    def removeprefix(self, part: bytes | bytearray) -> bytearray:
        return bytearray_of(self.seen().removeprefix(bytes_seen(part)))

    def removesuffix(self, part: bytes | bytearray) -> bytearray:
        return bytearray_of(self.seen().removesuffix(bytes_seen(part)))

    def strip(self, among: bytes | None = None) -> bytearray:
        return bytearray_of(self.seen().strip(among))

    def lstrip(self, among: bytes | None = None) -> bytearray:
        return bytearray_of(self.seen().lstrip(among))

    def rstrip(self, among: bytes | None = None) -> bytearray:
        return bytearray_of(self.seen().rstrip(among))

    def split(self, sep: bytes | None = None, maxsplit: int = -1) -> list[bytearray]:
        return bytearrays_of(self.seen().split(sep, maxsplit))

    def rsplit(self, sep: bytes | None = None, maxsplit: int = -1) -> list[bytearray]:
        return bytearrays_of(self.seen().rsplit(sep, maxsplit))

    def splitlines(self, keepends: bool = False) -> list[bytearray]:
        return bytearrays_of(self.seen().splitlines(keepends))

    def partition(self, sep: bytes) -> tuple[bytearray, bytearray, bytearray]:
        before, middle, after = self.seen().partition(sep)
        return bytearray_of(before), bytearray_of(middle), bytearray_of(after)

    def rpartition(self, sep: bytes) -> tuple[bytearray, bytearray, bytearray]:
        before, middle, after = self.seen().rpartition(sep)
        return bytearray_of(before), bytearray_of(middle), bytearray_of(after)

    def join(self, parts: list[bytes]) -> bytearray:
        return bytearray_of(self.seen().join(parts))

    def upper(self) -> bytearray:
        return bytearray_of(self.seen().upper())

    def lower(self) -> bytearray:
        return bytearray_of(self.seen().lower())

    def swapcase(self) -> bytearray:
        return bytearray_of(self.seen().swapcase())

    def title(self) -> bytearray:
        return bytearray_of(self.seen().title())

    def capitalize(self) -> bytearray:
        return bytearray_of(self.seen().capitalize())

    def isalpha(self) -> bool:
        return self.seen().isalpha()

    def isdigit(self) -> bool:
        return self.seen().isdigit()

    def isalnum(self) -> bool:
        return self.seen().isalnum()

    def isspace(self) -> bool:
        return self.seen().isspace()

    def islower(self) -> bool:
        return self.seen().islower()

    def isupper(self) -> bool:
        return self.seen().isupper()

    def isascii(self) -> bool:
        return self.seen().isascii()

    def istitle(self) -> bool:
        return self.seen().istitle()

    def ljust(self, width: int, fill: bytes = b" ") -> bytearray:
        return bytearray_of(self.seen().ljust(width, fill))

    def rjust(self, width: int, fill: bytes = b" ") -> bytearray:
        return bytearray_of(self.seen().rjust(width, fill))

    def center(self, width: int, fill: bytes = b" ") -> bytearray:
        return bytearray_of(self.seen().center(width, fill))

    def zfill(self, width: int) -> bytearray:
        return bytearray_of(self.seen().zfill(width))

    def expandtabs(self, tabsize: int = 8) -> bytearray:
        return bytearray_of(self.seen().expandtabs(tabsize))

    def translate(self, table: bytes | None, delete: bytes = b"") -> bytearray:
        return bytearray_of(self.seen().translate(table, delete))

    @staticmethod
    def maketrans(old: bytes, new: bytes) -> bytes:
        return bytes.maketrans(old, new)

    @staticmethod
    def fromhex(text: str) -> bytearray:
        return bytearray_of(bytes.fromhex(text))

    def hex(self, sep: str | bytes = "\0\0", bytes_per_sep: int = 1) -> str:
        return self.seen().hex(sep, bytes_per_sep)

    def decode(self, encoding: str = "utf-8", errors: str = "strict") -> str:
        return self.seen().decode(encoding, errors)

    @inner
    def __int__(self) -> int:
        return self.whole_number(10)

    @inner
    def whole_number(self, base: int) -> int:
        return self.seen().whole_number(base)

    @inner
    def __float__(self) -> float:
        return self.seen().__float__()

    @inner
    def only_byte(self) -> int:
        return self.seen().only_byte()


def checked_byte(byte: int) -> int:
    if byte < 0 or byte > 255:
        raise ValueError("byte must be in range(0, 256)")
    return byte


def bytes_new(held: str, start: int, count: int) -> str:
    if count == 0:
        return ""
    made = raw_text_new(count)
    raw_text_fill(made, 0, held, start, count)
    return raw_text_end(made, count, count)


def bytes_seen(part: bytes | bytearray) -> bytes:
    return part if isinstance(part, bytes) else part.seen()


def part_seen(part: int | bytes | bytearray) -> int | bytes:
    return part.seen() if isinstance(part, bytearray) else part


def bytearray_of(part: bytes) -> bytearray:
    made = bytearray()
    made.add_bytes(part)
    return made


def bytearrays_of(parts: list[bytes]) -> list[bytearray]:
    return [bytearray_of(part) for part in parts]
