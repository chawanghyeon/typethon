from typing import Self

from typethon import borrow, inout, own

__all__ = ["tuple"]


@counted
class tuple[T]:
    def __init__(self) -> None:
        self.items: Raw[T] = raw_none()
        self.holders: Raw[int] = raw_none()
        self.size: int = 0

    @inner
    def __del__(self: inout[Self]) -> None:
        if self.size == 0:
            return
        left = raw_at(self.holders, 0) - 1
        raw_put(self.holders, 0, left)
        if left > 0:
            return
        size = self.size
        items = self.items
        raw_free(self.holders)
        self.size = 0
        for at in range(size):
            raw_drop(items, at)
        raw_free(items)

    @inner
    def __share__(self) -> tuple[T, ...]:
        made: tuple[T, ...] = tuple()
        if self.size > 0:
            raw_put(self.holders, 0, raw_at(self.holders, 0) + 1)
            made.items = self.items
            made.holders = self.holders
            made.size = self.size
        return made

    @inner
    def __copy__(self) -> tuple[T, ...]:
        items: list[T] = list()
        items.reserve(self.size)
        for at in range(self.size):
            raw_put(items.items, at, raw_copy(raw_at(self.items, at)))
            items.size += 1
        return tuple_of(items)

    def __len__(self) -> int:
        return self.size

    @inner
    def spots(self) -> int:
        return self.size

    @inner
    def next_spot(self, at: int) -> int:
        return at + 1 if at + 1 < self.size else -1

    @inner
    def at_spot(self, at: int) -> borrow[T]:
        return raw_at(self.items, at)

    def __getitem__(self, at: int) -> borrow[T]:
        place = at + self.size if at < 0 else at
        if place < 0 or place >= self.size:
            raise IndexError("tuple index out of range")
        return raw_at(self.items, place)

    def __contains__(self, item: T) -> bool:
        for at in range(self.size):
            if raw_same(raw_at(self.items, at), item):
                return True
        return False

    def count(self, item: T) -> int:
        found = 0
        for at in range(self.size):
            if raw_same(raw_at(self.items, at), item):
                found += 1
        return found

    def index(self, item: T, start: int = 0, stop: int = 9223372036854775807) -> int:
        first = max(start + self.size, 0) if start < 0 else start
        last = stop + self.size if stop < 0 else stop
        for at in range(first, min(last, self.size)):
            if raw_same(raw_at(self.items, at), item):
                return at
        raise ValueError("tuple.index(x): x not in tuple")

    @inner
    def best_at(self, largest: bool) -> int:
        best = 0
        for at in range(1, self.size):
            one = raw_at(self.items, best)
            other = raw_at(self.items, at)
            if one < other if largest else other < one:
                best = at
        return best if self.size > 0 else -1

    @shares
    def __add__(self, other: tuple[T, ...]) -> tuple[T, ...]:
        made: list[T] = list()
        made.reserve(self.size + other.size)
        for at in range(self.size):
            made.append(raw_at(self.items, at))
        for at in range(other.size):
            made.append(raw_at(other.items, at))
        return tuple_of(made)

    @shares
    def __mul__(self, count: int) -> tuple[T, ...]:
        made: list[T] = list()
        for _ in range(count):
            for at in range(self.size):
                made.append(raw_at(self.items, at))
        return tuple_of(made)

    @shares
    def __rmul__(self, count: int) -> tuple[T, ...]:
        return self * count

    @inner
    def own_items(self: own[Self]) -> list[T]:
        made: list[T] = list()
        made.reserve(self.size)
        if self.size > 0 and raw_at(self.holders, 0) == 1:
            raw_send(made.items, 0, self.items, 0, self.size)
            made.size = self.size
            raw_free(self.items)
            raw_free(self.holders)
            self.size = 0
            return made
        for at in range(self.size):
            made.append(raw_copy(raw_at(self.items, at)))
        return made

    @inner
    @shares
    def __slice__(self, start: int | None, stop: int | None, step: int | None) -> tuple[T, ...]:
        by = slice_step(step)
        at = slice_start(start, by, self.size)
        made: list[T] = list()
        for _ in range(slice_count(at, slice_stop(stop, by, self.size), by)):
            made.append(raw_at(self.items, at))
            at += by
        return tuple_of(made)

    @inner
    def equals_like[Q](self, other: tuple[Q, ...]) -> bool:
        if self.size != other.size:
            return False
        for at in range(self.size):
            if raw_at(self.items, at) != raw_at(other.items, at):
                return False
        return True

    def __eq__(self, other: tuple[T, ...]) -> bool:
        if self.size != other.size:
            return False
        for at in range(self.size):
            if not raw_same(raw_at(self.items, at), raw_at(other.items, at)):
                return False
        return True

    def __lt__(self, other: tuple[T, ...]) -> bool:
        for at in range(min(self.size, other.size)):
            if not raw_same(raw_at(self.items, at), raw_at(other.items, at)):
                return raw_at(self.items, at) < raw_at(other.items, at)
        return self.size < other.size

    def __le__(self, other: tuple[T, ...]) -> bool:
        for at in range(min(self.size, other.size)):
            if not raw_same(raw_at(self.items, at), raw_at(other.items, at)):
                return raw_at(self.items, at) <= raw_at(other.items, at)
        return self.size <= other.size

    def __hash__(self) -> int:
        whole = 2870177450012600261
        for at in range(self.size):
            whole = hash_more(whole, raw_hash(raw_at(self.items, at)))
        return hash_done(whole, self.size)

    @inner
    def __show__(self, out: inout[TextMaker]) -> None:
        out.add("(")
        for at in range(self.size):
            if at > 0:
                out.add(", ")
            raw_show(raw_at(self.items, at), out)
        out.add(",)" if self.size == 1 else ")")


def tuple_place(at: int, size: int) -> int:
    place = at + size if at < 0 else at
    if place < 0 or place >= size:
        raise IndexError("tuple index out of range")
    return place


def tuple_of[T](items: own[list[T]]) -> tuple[T, ...]:
    made: tuple[T, ...] = tuple()
    if items.size > 0:
        made.items = items.items
        made.size = items.size
        made.holders = raw_new(1)
        raw_put(made.holders, 0, 1)
        items.items = raw_none()
        items.size = 0
        items.room = 0
    return made
