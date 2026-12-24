from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Final, Self

from typethon import borrow, inout, own

ESCAPES: Final = 1


def escaped(shown: str) -> str:
    return shown.replace("'", "\\'")


def holding(data: own[bytes]) -> bytearray:
    made = bytearray()
    made.data = data
    return made


def bytearray__of(source: Iterable[int]) -> bytearray:
    made = bytearray()
    for item in source:
        made.append(item)
    return made


def bytearray__of_bytes(source: bytes) -> bytearray:
    return holding(source)


def bytearray__of_size(source: int) -> bytearray:
    if source < 0:
        raise ValueError("negative count")
    return holding(bytes(source))


def bytearray__of_text(source: str, encoding: str, errors: str = "strict") -> bytearray:
    if errors == "strict":
        return holding(source.encode(encoding))
    if errors == "ignore":
        return holding(source.encode(encoding, "ignore"))
    if errors == "replace":
        return holding(source.encode(encoding, "replace"))
    if errors == "xmlcharrefreplace":
        return holding(source.encode(encoding, "xmlcharrefreplace"))
    raise LookupError(f"unknown error handler name '{errors}'")


def clamped(at: int | None, missing: int, length: int) -> int:
    if at is None:
        return missing
    if at < 0:
        return max(at + length, 0)
    return min(at, length)


def stepped(start: int | None, stop: int | None, step: int, length: int) -> list[int]:
    if step == 0:
        raise ValueError("slice step cannot be zero")
    if step > 0:
        return list(range(clamped(start, 0, length), clamped(stop, length, length), step))
    first = length - 1 if start is None else start + length if start < 0 else start
    last = -1 if stop is None else stop + length if stop < 0 else stop
    return list(range(max(min(first, length - 1), -1), max(min(last, length - 1), -1), step))


class bytearray:
    def __init__(self) -> None:
        self.data: bytes = b""

    def __bytes__(self) -> borrow[bytes]:
        return self.data

    def __len__(self) -> int:
        return len(self.data)

    def __iter__(self) -> Iterator[int]:
        for byte in self.data:
            yield byte

    def __repr__(self) -> str:
        shown = repr(self.data)
        return f"bytearray({escaped(shown)})" if ESCAPES == 1 and shown[1] == '"' else f"bytearray({shown})"

    def __getitem__(self, i: int) -> int:
        return ttw__native_bytearray_item(self.data, i)

    def ttw__getitem__(self, start: int | None, stop: int | None, step: int | None) -> bytearray:
        length = len(self.data)
        if step is None or step == 1:
            return holding(self.data[clamped(start, 0, length) : clamped(stop, length, length)])
        return holding(bytes([self.data[i] for i in stepped(start, stop, step, length)]))

    def __setitem__(self: inout[Self], i: int, value: int) -> None:
        ttw__native_bytearray_store(self.data, i, value)

    def ttw__setitem__(
        self: inout[Self], value: Iterable[int], start: int | None, stop: int | None, step: int | None
    ) -> None:
        made = bytearray()
        for item in value:
            made.append(item)
        self.set_slice(made.data, start, stop, step)

    def set_slice(self: inout[Self], value: bytes, start: int | None, stop: int | None, step: int | None) -> None:
        length = len(self.data)
        if step is None or step == 1:
            first = clamped(start, 0, length)
            last = max(clamped(stop, length, length), first)
            ttw__native_bytearray_splice(self.data, first, last, value)
            return
        if value == b"":
            self.delete_slice(start, stop, step)
            return
        places = stepped(start, stop, step, length)
        if len(places) != len(value):
            raise ValueError(f"attempt to assign bytes of size {len(value)} to extended slice of size {len(places)}")
        for place, byte in zip(places, value, strict=True):
            ttw__native_bytearray_store(self.data, place, byte)

    def __delitem__(self: inout[Self], i: int) -> None:
        place = i + len(self.data) if i < 0 else i
        if place < 0 or place >= len(self.data):
            raise IndexError("bytearray index out of range")
        ttw__native_bytearray_splice(self.data, place, place + 1, b"")

    def ttw__delitem__(self: inout[Self], start: int | None, stop: int | None, step: int | None) -> None:
        self.delete_slice(start, stop, step)

    def delete_slice(self: inout[Self], start: int | None, stop: int | None, step: int | None) -> None:
        length = len(self.data)
        if step is None or step == 1:
            first = clamped(start, 0, length)
            ttw__native_bytearray_splice(self.data, first, max(clamped(stop, length, length), first), b"")
            return
        kept = b""
        at = 0
        for place in sorted(stepped(start, stop, step, length)):
            kept += self.data[at:place]
            at = place + 1
        self.data = kept + self.data[at:]

    def __contains__(self, value: int) -> bool:
        return value in self.data

    def contains_bytes(self, value: bytes) -> bool:
        return value in self.data

    def __eq__(self, other: bytearray) -> bool:
        return self.data == other.data

    def equals_bytes(self, other: bytes) -> bool:
        return self.data == other

    def __lt__(self, other: bytearray) -> bool:
        return self.data < other.data

    def less_bytes(self, other: bytes) -> bool:
        return self.data < other

    def __le__(self, other: bytearray) -> bool:
        return self.data <= other.data

    def most_bytes(self, other: bytes) -> bool:
        return self.data <= other

    def __gt__(self, other: bytearray) -> bool:
        return self.data > other.data

    def more_bytes(self, other: bytes) -> bool:
        return self.data > other

    def __ge__(self, other: bytearray) -> bool:
        return self.data >= other.data

    def least_bytes(self, other: bytes) -> bool:
        return self.data >= other

    def __add__(self, other: bytes) -> bytearray:
        return holding(self.data + other)

    def __radd__(self, other: bytes) -> bytes:
        return other + self.data

    def __mul__(self, count: int) -> bytearray:
        return holding(self.data * count)

    def __rmul__(self, count: int) -> bytearray:
        return holding(self.data * count)

    def __iadd__(self: inout[Self], other: bytes) -> Self:
        self.data += other
        return self

    def __imul__(self: inout[Self], count: int) -> Self:
        self.data = self.data * count
        return self

    def append(self: inout[Self], value: int) -> None:
        ttw__native_bytearray_push(self.data, value)

    def extend_bytes(self: inout[Self], items: bytes) -> None:
        self.data += items

    def extend(self: inout[Self], items: Iterable[int]) -> None:
        length = len(self.data)
        for item in items:
            if item < 0 or item > 255:
                ttw__native_bytearray_splice(self.data, length, len(self.data), b"")
                raise ValueError("byte must be in range(0, 256)")
            ttw__native_bytearray_push(self.data, item)

    def insert(self: inout[Self], i: int, value: int) -> None:
        if value < 0 or value > 255:
            raise ValueError("byte must be in range(0, 256)")
        place = clamped(i, 0, len(self.data))
        ttw__native_bytearray_splice(self.data, place, place, bytes([value]))

    def pop(self: inout[Self], i: int = -1) -> int:
        if len(self.data) == 0:
            raise IndexError("pop from empty bytearray")
        place = i + len(self.data) if i < 0 else i
        if place < 0 or place >= len(self.data):
            raise IndexError("pop index out of range")
        value = self.data[place]
        ttw__native_bytearray_splice(self.data, place, place + 1, b"")
        return value

    def remove(self: inout[Self], value: int) -> None:
        if value < 0 or value > 255:
            raise ValueError("byte must be in range(0, 256)")
        place = self.data.find(bytes([value]))
        if place < 0:
            raise ValueError("value not found in bytearray")
        ttw__native_bytearray_splice(self.data, place, place + 1, b"")

    def clear(self: inout[Self]) -> None:
        self.data = b""

    def reverse(self: inout[Self]) -> None:
        ttw__native_bytearray_reverse(self.data)

    def copy(self) -> bytearray:
        return holding(self.data)

    def join(self, parts: list[bytes]) -> bytearray:
        return holding(self.data.join(parts))

    def split(self, sep: bytes | None = None, maxsplit: int = -1) -> list[bytearray]:
        parts = self.data.split(None, maxsplit) if sep is None else self.data.split(sep, maxsplit)
        return [holding(part) for part in parts]

    def rsplit(self, sep: bytes | None = None, maxsplit: int = -1) -> list[bytearray]:
        parts = self.data.rsplit(None, maxsplit) if sep is None else self.data.rsplit(sep, maxsplit)
        return [holding(part) for part in parts]

    def splitlines(self, keepends: bool = False) -> list[bytearray]:
        return [holding(part) for part in (self.data.splitlines(True) if keepends else self.data.splitlines())]

    def partition(self, sep: bytes) -> tuple[bytearray, bytearray, bytearray]:
        before, middle, after = self.data.partition(sep)
        return holding(before), holding(middle), holding(after)

    def rpartition(self, sep: bytes) -> tuple[bytearray, bytearray, bytearray]:
        before, middle, after = self.data.rpartition(sep)
        return holding(before), holding(middle), holding(after)

    def replace(self, old: bytes, new: bytes, count: int = -1) -> bytearray:
        return holding(self.data.replace(old, new, count))

    def translate(self, table: bytes | None, delete: bytes = b"") -> bytearray:
        return holding(self.data.translate(None, delete) if table is None else self.data.translate(table, delete))

    def strip(self, chars: bytes | None = None) -> bytearray:
        return holding(self.data.strip() if chars is None else self.data.strip(chars))

    def lstrip(self, chars: bytes | None = None) -> bytearray:
        return holding(self.data.lstrip() if chars is None else self.data.lstrip(chars))

    def rstrip(self, chars: bytes | None = None) -> bytearray:
        return holding(self.data.rstrip() if chars is None else self.data.rstrip(chars))

    def ljust(self, width: int, fill: bytes = b" ") -> bytearray:
        return holding(self.data.ljust(width, fill))

    def rjust(self, width: int, fill: bytes = b" ") -> bytearray:
        return holding(self.data.rjust(width, fill))

    def center(self, width: int, fill: bytes = b" ") -> bytearray:
        return holding(self.data.center(width, fill))

    def upper(self) -> bytearray:
        return holding(self.data.upper())

    def lower(self) -> bytearray:
        return holding(self.data.lower())

    def title(self) -> bytearray:
        return holding(self.data.title())

    def capitalize(self) -> bytearray:
        return holding(self.data.capitalize())

    def swapcase(self) -> bytearray:
        return holding(self.data.swapcase())

    def zfill(self, width: int) -> bytearray:
        return holding(self.data.zfill(width))

    def expandtabs(self, tabsize: int = 8) -> bytearray:
        return holding(self.data.expandtabs(tabsize))

    def removeprefix(self, prefix: bytes) -> bytearray:
        return holding(self.data.removeprefix(prefix))

    def removesuffix(self, suffix: bytes) -> bytearray:
        return holding(self.data.removesuffix(suffix))

    @staticmethod
    def fromhex(text: str) -> bytearray:
        return holding(bytes.fromhex(text))

    @staticmethod
    def maketrans(old: bytes, new: bytes) -> bytes:
        return bytes.maketrans(old, new)


__all__ = ["bytearray", "bytearray__of"]
