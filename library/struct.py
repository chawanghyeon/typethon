from collections.abc import Iterator
from typing import Self

from _digests import Octets, octets
from typethon import inout, own

__all__ = ["Struct", "calcsize", "error", "iter_unpack", "pack", "pack_into", "unpack", "unpack_from"]

Value = bool | int | float | bytes
LARGEST = 9223372036854775807
SIZES = {
    "x": 1, "c": 1, "b": 1, "B": 1, "?": 1, "h": 2, "H": 2, "e": 2, "i": 4, "I": 4, "l": 4, "L": 4,
    "f": 4, "q": 8, "Q": 8, "d": 8, "s": 1, "p": 1,
}
WHOLE, REAL, TEST, TEXT = 0, 1, 2, 3
NAMES = ["int", "float", "bool", "bytes"]
KINDS = {101: REAL, 102: REAL, 100: REAL, 63: TEST, 99: TEXT, 115: TEXT, 112: TEXT}
SIGNED = b"bhilqn"
CHAR, SIZED = 99, 112
NATIVE = {"l": 8, "L": 8, "n": 8, "N": 8, "P": 8}


class error(Exception):
    pass


def raw_bits(x: float) -> int: ...


def raw_float(x: int) -> float: ...


def raw_shift_left(x: int, by: int) -> int: ...


@handle
class Field:
    def __init__(self, code: int, start: int, width: int) -> None:
        self.code: int = code
        self.start: int = start
        self.width: int = width
        self.kind: int = KINDS.get(code, WHOLE)
        self.is_signed: bool = code in SIGNED

    def type(self) -> str:
        return NAMES[self.kind]


@handle
class Layout:
    def __init__(self, fields: own[list[Field]], size: int, is_little: bool) -> None:
        self.fields: list[Field] = fields
        self.size: int = size
        self.is_little: bool = is_little


LAYOUTS: dict[str, Layout] = {}


def laid(format: str | bytes) -> Layout:
    global LAYOUTS
    text = format if isinstance(format, str) else format.decode("latin-1")
    known = LAYOUTS.get(text)
    if known is not None:
        return known
    made = read(text)
    if len(LAYOUTS) >= 100:
        LAYOUTS.clear()
    LAYOUTS[text] = made
    return made


def read(text: str) -> Layout:
    if "\0" in text:
        raise error("embedded null character")
    text.encode("ascii")
    mode = text[0] if text != "" and text[0] in "@=<>!" else "@"
    is_native = mode == "@"
    fields: list[Field] = []
    size = at = 0
    if text != "" and text[0] in "@=<>!":
        at = 1
    while at < len(text):
        code = text[at]
        at += 1
        if code.isspace():
            continue
        count = 1
        if code.isdigit():
            count = 0
            while code.isdigit():
                if count > LARGEST // 10 - 1:
                    raise error("total struct size too long")
                count = count * 10 + int(code)
                if at == len(text):
                    raise error("repeat count given without format specifier")
                code = text[at]
                at += 1
        width = NATIVE.get(code, 0) if is_native else 0
        if width == 0:
            width = SIZES.get(code, 0)
        if width == 0:
            raise error("bad char in struct format")
        if is_native:
            size = (size + width - 1) // width * width
        if count > (LARGEST - size) // width:
            raise error("total struct size too long")
        if code in "sp":
            fields.append(Field(ord(code), size, count))
        elif code != "x":
            for place in range(count):
                fields.append(Field(ord(code), size + place * width, width))
        size += count * width
    return Layout(fields, size, mode in "@=<")


def narrowed(value: float, size: int) -> int:
    bits = raw_bits(value)
    held, top = (23, 255) if size == 4 else (10, 31)
    sign = 1 << (8 * size - 1) if bits < 0 else 0
    power = bits >> 52 & 2047
    part = bits & 4503599627370495
    if power == 2047:
        kept = part >> (52 - held)
        return sign | top << held | (1 << (held - 1) if kept == 0 and part != 0 else kept)
    power += top // 2 - 1023
    part |= 4503599627370496
    dropped = 52 - held
    if power <= 0:
        dropped += 1 - power
        power = 1
    if dropped > 54:
        return sign
    low = part & ((1 << dropped) - 1)
    half = 1 << (dropped - 1)
    kept = part >> dropped
    if low > half or (low == half and kept & 1 == 1):
        kept += 1
    made = ((power - 1) << held) + kept
    if made >= top << held:
        raise OverflowError(f"float too large to pack with {'f' if size == 4 else 'e'} format")
    return sign | made


def widened(bits: int, size: int) -> float:
    held, top = (23, 255) if size == 4 else (10, 31)
    power = bits >> held & top
    part = bits & ((1 << held) - 1)
    if power == 0:
        made = float(part) / float(1 << (top // 2 - 1)) / float(1 << held) if size == 2 else part / 2.0**149
    elif power == top:
        made = raw_float(2047 << 52 | part << (52 - held))
    else:
        made = raw_float((power - top // 2 + 1023) << 52 | part << (52 - held))
    return -made if bits >> (8 * size - 1) != 0 else made


def put(text: str, spot: int, bits: int, size: int, is_little: bool) -> None:
    for at in range(size):
        raw_text_put(text, spot + (at if is_little else size - 1 - at), bits >> (8 * at) & 255)


def whole_of(value: Value) -> int:
    if isinstance(value, bool):
        return 1 if value else 0
    if isinstance(value, int):
        return value
    raise error("required argument is not an integer")


def float_of(value: Value) -> float:
    if isinstance(value, float):
        return value
    if isinstance(value, bytes):
        raise error("required argument is not a float")
    return float(whole_of(value))


def put_whole(text: str, spot: int, field: Field, value: int, is_little: bool) -> None:
    width = field.width
    if field.is_signed:
        high = LARGEST >> (64 - 8 * width)
        low = -high - 1
        if value < low or value > high:
            raise error(f"'{chr(field.code)}' format requires {low} <= number <= {high}")
    elif field.code != 80:
        limit = "18446744073709551615" if width == 8 else str((1 << (8 * width)) - 1)
        if value < 0 or (width < 8 and value >> (8 * width) != 0):
            raise error(f"'{chr(field.code)}' format requires 0 <= number <= {limit}")
    put(text, spot, value, width, is_little)


def put_bytes(text: str, spot: int, field: Field, value: Value) -> None:
    if not isinstance(value, bytes):
        if field.code == CHAR:
            raise error("char format requires a bytes object of length 1")
        raise error(f"argument for '{chr(field.code)}' must be a bytes object")
    size = len(value)
    if field.code == CHAR and size != 1:
        raise error("char format requires a bytes object of length 1")
    shift = 0
    if field.code == SIZED and field.width > 0:
        shift = 1
        raw_text_put(text, spot, min(size, field.width - 1, 255))
    raw_text_fill(text, spot + shift, value.held, 0, min(size, field.width - shift))


def packed(layout: Layout, values: tuple[Value, ...], name: str) -> bytes:
    if len(values) != len(layout.fields):
        raise error(f"{name} expected {len(layout.fields)} items for packing (got {len(values)})")
    text = raw_text_new(layout.size)
    for at in range(layout.size):
        raw_text_put(text, at, 0)
    for place, field in enumerate(layout.fields):
        value = values[place]
        if field.kind == WHOLE:
            put_whole(text, field.start, field, whole_of(value), layout.is_little)
        elif field.kind == TEXT:
            put_bytes(text, field.start, field, value)
        elif field.kind == TEST:
            raw_text_put(text, field.start, 1 if value else 0)
        elif field.width == 8:
            put(text, field.start, raw_bits(float_of(value)), 8, layout.is_little)
        else:
            put(text, field.start, narrowed(float_of(value), field.width), field.width, layout.is_little)
    return bytes(raw_text_end(text, layout.size, layout.size))


class Fields:
    def __init__(self, layout: Layout, data: bytes, base: int) -> None:
        self.layout: Layout = layout
        self.data: bytes = data
        self.base: int = base
        self.at: int = 0

    def sees(self, kind: str) -> bool:
        return self.layout.fields[self.at].type() == kind

    def found(self, kind: int) -> Field:
        field = self.layout.fields[self.at]
        if field.kind != kind:
            raise TypeError(f"value {self.at + 1} of this format is of type {field.type()}, not {NAMES[kind]}")
        return field

    def bits(self, field: Field) -> int:
        made = 0
        size = field.width
        start = self.base + field.start
        for at in range(size):
            byte = self.data[start + (at if self.layout.is_little else size - 1 - at)]
            made |= raw_shift_left(byte, 8 * at)
        return made

    def take_none(self) -> None:
        raise TypeError("a format gives no None")

    def take_bool(self) -> bool:
        return self.data[self.base + self.found(TEST).start] != 0

    def take_int(self) -> int:
        field = self.found(WHOLE)
        made = self.bits(field)
        if field.is_signed and field.width < 8:
            top = 1 << (8 * field.width - 1)
            return (made ^ top) - top
        if made < 0 and not field.is_signed:
            raise OverflowError("an unsigned number of 64 bits does not fit in an int of typethon")
        return made

    def take_float(self) -> float:
        field = self.found(REAL)
        made = self.bits(field)
        return raw_float(made) if field.width == 8 else widened(made, field.width)

    def take_bytes(self) -> bytes:
        field = self.found(TEXT)
        start = self.base + field.start
        if field.code != SIZED:
            return self.data[start : start + field.width]
        size = 0 if field.width == 0 else min(self.data[start], field.width - 1)
        return self.data[start + 1 : start + 1 + size]

    def take_Any(self) -> Any:
        kind = self.layout.fields[self.at].type()
        if kind == "int":
            return Any(self.take_int())
        if kind == "float":
            return Any(self.take_float())
        return Any(self.take_bool()) if kind == "bool" else any_whole(self.take_bytes())

    def take_tuple[P](self: inout[Self]) -> tuple[P, ...]:
        rows: list[P] = []
        for at in range(len(self.layout.fields)):
            self.at = at
            rows.append(raw_take_as(self, rows))
        return tuple(rows)

    def take_part(self: inout[Self], at: int) -> None:
        count = len(self.layout.fields)
        if at >= count:
            raise TypeError(f"a tuple of more than {at} values cannot hold the {count} of this format")
        self.at = at

    def take_parts_end(self) -> None:
        count = len(self.layout.fields)
        if self.at + 1 < count:
            raise TypeError(f"a tuple of {self.at + 1} values cannot hold the {count} of this format")


def taken[G: tuple[Value, ...]](layout: Layout, data: bytes, base: int) -> G:
    rows: list[G] = []
    reader = Fields(layout, data, base)
    rows.append(raw_take_as(reader, rows))
    return rows.pop()


def whole(layout: Layout, buffer: Octets) -> bytes:
    data = octets(buffer)
    if len(data) != layout.size:
        raise error(f"unpack requires a buffer of {layout.size} bytes")
    return data


def placed(layout: Layout, length: int, offset: int, is_packing: bool) -> int:
    size = layout.size
    if offset < 0:
        if offset + size > 0:
            lacks = "no space to pack" if is_packing else "not enough data to unpack"
            raise error(f"{lacks} {size} bytes at offset {offset}")
        if offset + length < 0:
            raise error(f"offset {offset} out of range for {length}-byte buffer")
        offset += length
    if length - offset < size:
        does = "pack" if is_packing else "unpack"
        raise error(
            f"{does}_{'into' if is_packing else 'from'} requires a buffer of at least {size + offset} bytes for "
            f"{does}ing {size} bytes at offset {offset} (actual buffer size is {length})"
        )
    return offset


def full(layout: Layout, buffer: Octets) -> int:
    size = len(buffer)
    if layout.size == 0:
        raise error("cannot iteratively unpack with a struct of length 0")
    if size % layout.size != 0:
        raise error(f"iterative unpacking requires a buffer of a multiple of {layout.size} bytes")
    return size


@handle
class Struct:
    def __init__(self, format: str | bytes) -> None:
        self.layout: Layout = laid(format)
        self.source: str = format if isinstance(format, str) else format.decode("latin-1")

    @property
    def format(self) -> str:
        return self.source

    @property
    def size(self) -> int:
        return self.layout.size

    def pack(self, *values: Value) -> bytes:
        return packed(self.layout, values, "pack")

    def pack_into(self, buffer: inout[bytearray], offset: int, *values: Value) -> None:
        stored(self.layout, buffer, offset, values)

    def unpack(self, buffer: Octets) -> tuple[Any, ...]:
        return taken(self.layout, whole(self.layout, buffer), 0)

    def unpack__typed[G: tuple[Value, ...]](self, buffer: Octets) -> G:
        return taken(self.layout, whole(self.layout, buffer), 0)

    def unpack_from(self, buffer: Octets, offset: int = 0) -> tuple[Any, ...]:
        data = octets(buffer)
        return taken(self.layout, data, placed(self.layout, len(data), offset, False))

    def unpack_from__typed[G: tuple[Value, ...]](self, buffer: Octets, offset: int) -> G:
        data = octets(buffer)
        return taken(self.layout, data, placed(self.layout, len(data), offset, False))

    def iter_unpack(self, buffer: Octets) -> Iterator[tuple[Any, ...]]:
        for base in range(0, full(self.layout, buffer), self.layout.size):
            yield taken(self.layout, octets(buffer), base)

    def iter_unpack__typed[G: tuple[Value, ...]](self, buffer: Octets) -> Iterator[G]:
        for base in range(0, full(self.layout, buffer), self.layout.size):
            yield taken(self.layout, octets(buffer), base)

    def __repr__(self) -> str:
        return f"Struct({self.source!r})"


def stored(layout: Layout, buffer: inout[bytearray], offset: int, values: tuple[Value, ...]) -> None:
    if len(values) != len(layout.fields):
        raise error(f"pack_into expected {len(layout.fields)} items for packing (got {len(values)})")
    start = placed(layout, len(buffer), offset, True)
    buffer[start : start + layout.size] = packed(layout, values, "pack_into")


def calcsize(format: str | bytes, /) -> int:
    return laid(format).size


def pack(format: str | bytes, /, *values: Value) -> bytes:
    return packed(laid(format), values, "pack")


def pack_into(format: str | bytes, buffer: inout[bytearray], offset: int, /, *values: Value) -> None:
    stored(laid(format), buffer, offset, values)


def unpack(format: str | bytes, buffer: Octets, /) -> tuple[Any, ...]:
    return Struct(format).unpack(buffer)


def unpack__typed[G: tuple[Value, ...]](format: str | bytes, buffer: Octets) -> G:
    layout = laid(format)
    return taken(layout, whole(layout, buffer), 0)


def unpack_from(format: str | bytes, /, buffer: Octets, offset: int = 0) -> tuple[Any, ...]:
    return Struct(format).unpack_from(buffer, offset)


def unpack_from__typed[G: tuple[Value, ...]](format: str | bytes, buffer: Octets, offset: int) -> G:
    layout = laid(format)
    data = octets(buffer)
    return taken(layout, data, placed(layout, len(data), offset, False))


def iter_unpack(format: str | bytes, buffer: Octets, /) -> Iterator[tuple[Any, ...]]:
    layout = laid(format)
    for base in range(0, full(layout, buffer), layout.size):
        yield taken(layout, octets(buffer), base)


def iter_unpack__typed[G: tuple[Value, ...]](format: str | bytes, buffer: Octets) -> Iterator[G]:
    layout = laid(format)
    for base in range(0, full(layout, buffer), layout.size):
        yield taken(layout, octets(buffer), base)
