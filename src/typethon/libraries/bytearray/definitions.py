from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Final, Self

from typethon import borrow, inout, own

ESCAPES: Final = 1


def escaped(shown: str) -> str:
    return shown.replace("'", "\\'")


def holding(data: own[bytes]) -> bytearray:
    made = bytearray()
    made.ttw__data = data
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
        self.ttw__data: bytes = b""

    def __bytes__(self) -> borrow[bytes]:
        return self.ttw__data

    def __len__(self) -> int:
        return len(self.ttw__data)

    def __iter__(self) -> Iterator[int]:
        for byte in self.ttw__data:
            yield byte

    def __repr__(self) -> str:
        shown = repr(self.ttw__data)
        return f"bytearray({escaped(shown)})" if ESCAPES == 1 and shown[1] == '"' else f"bytearray({shown})"

    def __getitem__(self, i: int) -> int:
        return ttw__native_bytearray_item(self.ttw__data, i)

    def ttw__getitem__(self, start: int | None, stop: int | None, step: int | None) -> bytearray:
        length = len(self.ttw__data)
        if step is None or step == 1:
            return holding(self.ttw__data[clamped(start, 0, length) : clamped(stop, length, length)])
        return holding(bytes([self.ttw__data[i] for i in stepped(start, stop, step, length)]))

    def __setitem__(self: inout[Self], i: int, value: int) -> None:
        ttw__native_bytearray_store(self.ttw__data, i, value)

    def ttw__setitem__(
        self: inout[Self], value: Iterable[int], start: int | None, stop: int | None, step: int | None
    ) -> None:
        made = bytearray()
        for item in value:
            made.append(item)
        self.ttw__set_slice(made.ttw__data, start, stop, step)

    def ttw__set_slice(self: inout[Self], value: bytes, start: int | None, stop: int | None, step: int | None) -> None:
        length = len(self.ttw__data)
        if step is None or step == 1:
            first = clamped(start, 0, length)
            last = max(clamped(stop, length, length), first)
            ttw__native_bytearray_splice(self.ttw__data, first, last, value)
            return
        if value == b"":
            self.ttw__delete_slice(start, stop, step)
            return
        places = stepped(start, stop, step, length)
        if len(places) != len(value):
            raise ValueError(f"attempt to assign bytes of size {len(value)} to extended slice of size {len(places)}")
        for place, byte in zip(places, value, strict=True):
            ttw__native_bytearray_store(self.ttw__data, place, byte)

    def __delitem__(self: inout[Self], i: int) -> None:
        place = i + len(self.ttw__data) if i < 0 else i
        if place < 0 or place >= len(self.ttw__data):
            raise IndexError("bytearray index out of range")
        ttw__native_bytearray_splice(self.ttw__data, place, place + 1, b"")

    def ttw__delitem__(self: inout[Self], start: int | None, stop: int | None, step: int | None) -> None:
        self.ttw__delete_slice(start, stop, step)

    def ttw__delete_slice(self: inout[Self], start: int | None, stop: int | None, step: int | None) -> None:
        length = len(self.ttw__data)
        if step is None or step == 1:
            first = clamped(start, 0, length)
            ttw__native_bytearray_splice(self.ttw__data, first, max(clamped(stop, length, length), first), b"")
            return
        kept = b""
        at = 0
        for place in sorted(stepped(start, stop, step, length)):
            kept += self.ttw__data[at:place]
            at = place + 1
        self.ttw__data = kept + self.ttw__data[at:]

    def __contains__(self, value: int) -> bool:
        return value in self.ttw__data

    def ttw__contains_bytes(self, value: bytes) -> bool:
        return value in self.ttw__data

    def __eq__(self, other: bytearray) -> bool:
        return self.ttw__data == other.ttw__data

    def ttw__equals_bytes(self, other: bytes) -> bool:
        return self.ttw__data == other

    def __lt__(self, other: bytearray) -> bool:
        return self.ttw__data < other.ttw__data

    def ttw__less_bytes(self, other: bytes) -> bool:
        return self.ttw__data < other

    def __le__(self, other: bytearray) -> bool:
        return self.ttw__data <= other.ttw__data

    def ttw__most_bytes(self, other: bytes) -> bool:
        return self.ttw__data <= other

    def __gt__(self, other: bytearray) -> bool:
        return self.ttw__data > other.ttw__data

    def ttw__more_bytes(self, other: bytes) -> bool:
        return self.ttw__data > other

    def __ge__(self, other: bytearray) -> bool:
        return self.ttw__data >= other.ttw__data

    def ttw__least_bytes(self, other: bytes) -> bool:
        return self.ttw__data >= other

    def __add__(self, other: bytes) -> bytearray:
        return holding(self.ttw__data + other)

    def __radd__(self, other: bytes) -> bytes:
        return other + self.ttw__data

    def __mul__(self, count: int) -> bytearray:
        return holding(self.ttw__data * count)

    def __rmul__(self, count: int) -> bytearray:
        return holding(self.ttw__data * count)

    def __iadd__(self: inout[Self], other: bytes) -> Self:
        self.ttw__data += other
        return self

    def __imul__(self: inout[Self], count: int) -> Self:
        self.ttw__data = self.ttw__data * count
        return self

    def append(self: inout[Self], value: int) -> None:
        ttw__native_bytearray_push(self.ttw__data, value)

    def ttw__extend_bytes(self: inout[Self], items: bytes) -> None:
        self.ttw__data += items

    def extend(self: inout[Self], items: Iterable[int]) -> None:
        length = len(self.ttw__data)
        for item in items:
            if item < 0 or item > 255:
                ttw__native_bytearray_splice(self.ttw__data, length, len(self.ttw__data), b"")
                raise ValueError("byte must be in range(0, 256)")
            ttw__native_bytearray_push(self.ttw__data, item)

    def insert(self: inout[Self], i: int, value: int) -> None:
        if value < 0 or value > 255:
            raise ValueError("byte must be in range(0, 256)")
        place = clamped(i, 0, len(self.ttw__data))
        ttw__native_bytearray_splice(self.ttw__data, place, place, bytes([value]))

    def pop(self: inout[Self], i: int = -1) -> int:
        if len(self.ttw__data) == 0:
            raise IndexError("pop from empty bytearray")
        place = i + len(self.ttw__data) if i < 0 else i
        if place < 0 or place >= len(self.ttw__data):
            raise IndexError("pop index out of range")
        value = self.ttw__data[place]
        ttw__native_bytearray_splice(self.ttw__data, place, place + 1, b"")
        return value

    def remove(self: inout[Self], value: int) -> None:
        if value < 0 or value > 255:
            raise ValueError("byte must be in range(0, 256)")
        place = self.ttw__data.find(bytes([value]))
        if place < 0:
            raise ValueError("value not found in bytearray")
        ttw__native_bytearray_splice(self.ttw__data, place, place + 1, b"")

    def clear(self: inout[Self]) -> None:
        self.ttw__data = b""

    def reverse(self: inout[Self]) -> None:
        ttw__native_bytearray_reverse(self.ttw__data)

    def copy(self) -> bytearray:
        return holding(self.ttw__data)

    def join(self, parts: list[bytes]) -> bytearray:
        return holding(self.ttw__data.join(parts))

    def split(self, sep: bytes | None = None, maxsplit: int = -1) -> list[bytearray]:
        parts = self.ttw__data.split(None, maxsplit) if sep is None else self.ttw__data.split(sep, maxsplit)
        return [holding(part) for part in parts]

    def rsplit(self, sep: bytes | None = None, maxsplit: int = -1) -> list[bytearray]:
        parts = self.ttw__data.rsplit(None, maxsplit) if sep is None else self.ttw__data.rsplit(sep, maxsplit)
        return [holding(part) for part in parts]

    def splitlines(self, keepends: bool = False) -> list[bytearray]:
        return [
            holding(part) for part in (self.ttw__data.splitlines(True) if keepends else self.ttw__data.splitlines())
        ]

    def partition(self, sep: bytes) -> tuple[bytearray, bytearray, bytearray]:
        before, middle, after = self.ttw__data.partition(sep)
        return holding(before), holding(middle), holding(after)

    def rpartition(self, sep: bytes) -> tuple[bytearray, bytearray, bytearray]:
        before, middle, after = self.ttw__data.rpartition(sep)
        return holding(before), holding(middle), holding(after)

    def replace(self, old: bytes, new: bytes, count: int = -1) -> bytearray:
        return holding(self.ttw__data.replace(old, new, count))

    def translate(self, table: bytes | None, delete: bytes = b"") -> bytearray:
        return holding(
            self.ttw__data.translate(None, delete) if table is None else self.ttw__data.translate(table, delete)
        )

    def strip(self, chars: bytes | None = None) -> bytearray:
        return holding(self.ttw__data.strip() if chars is None else self.ttw__data.strip(chars))

    def lstrip(self, chars: bytes | None = None) -> bytearray:
        return holding(self.ttw__data.lstrip() if chars is None else self.ttw__data.lstrip(chars))

    def rstrip(self, chars: bytes | None = None) -> bytearray:
        return holding(self.ttw__data.rstrip() if chars is None else self.ttw__data.rstrip(chars))

    def ljust(self, width: int, fill: bytes = b" ") -> bytearray:
        return holding(self.ttw__data.ljust(width, fill))

    def rjust(self, width: int, fill: bytes = b" ") -> bytearray:
        return holding(self.ttw__data.rjust(width, fill))

    def center(self, width: int, fill: bytes = b" ") -> bytearray:
        return holding(self.ttw__data.center(width, fill))

    def upper(self) -> bytearray:
        return holding(self.ttw__data.upper())

    def lower(self) -> bytearray:
        return holding(self.ttw__data.lower())

    def title(self) -> bytearray:
        return holding(self.ttw__data.title())

    def capitalize(self) -> bytearray:
        return holding(self.ttw__data.capitalize())

    def swapcase(self) -> bytearray:
        return holding(self.ttw__data.swapcase())

    def zfill(self, width: int) -> bytearray:
        return holding(self.ttw__data.zfill(width))

    def expandtabs(self, tabsize: int = 8) -> bytearray:
        return holding(self.ttw__data.expandtabs(tabsize))

    def removeprefix(self, prefix: bytes) -> bytearray:
        return holding(self.ttw__data.removeprefix(prefix))

    def removesuffix(self, suffix: bytes) -> bytearray:
        return holding(self.ttw__data.removesuffix(suffix))

    @staticmethod
    def fromhex(text: str) -> bytearray:
        return holding(bytes.fromhex(text))

    @staticmethod
    def maketrans(old: bytes, new: bytes) -> bytes:
        return bytes.maketrans(old, new)


__all__ = ["bytearray", "bytearray__of"]
