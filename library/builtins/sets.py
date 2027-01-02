from typing import Self

from typethon import borrow, inout, own

__all__ = ["set"]

EMPTY = 0
LIVE = 1
GONE = 2
EXACT = 3


class set[T]:
    def __init__(self) -> None:
        self.items: Raw[T] = raw_none()
        self.hashes: Raw[int] = raw_none()
        self.marks: str = ""
        self.slots: int = 0
        self.fill: int = 0
        self.size: int = 0
        self.finger: int = 0

    @inner
    def __del__(self: inout[Self]) -> None:
        self.clear()

    @inner
    def __copy__(self) -> set[T]:
        made: set[T] = set()
        if self.size == 0:
            return made
        made.make_room(self.size)
        is_same = made.slots == self.slots and self.fill == self.size
        for at in range(self.slots):
            if self.is_live(at):
                hash = self.hash_at(at)
                to = at if is_same else made.empty_slot(hash)
                raw_put(made.items, to, raw_copy(raw_at(self.items, at)))
                made.keep_hash(to, hash)
                raw_text_put(made.marks, to, LIVE)
        made.size = self.size
        made.fill = self.size
        return made

    def __len__(self) -> int:
        return self.size

    def clear(self: inout[Self]) -> None:
        items = self.items
        hashes = self.hashes
        marks = self.marks
        slots = self.slots
        self.items = raw_none()
        self.hashes = raw_none()
        self.marks = ""
        self.slots = 0
        self.fill = 0
        self.size = 0
        for at in range(slots):
            if raw_text_byte(marks, at) == LIVE:
                raw_drop(items, at)
        raw_free(items)
        raw_free(hashes)

    @inner
    def hash_at(self, at: int) -> int:
        if raw_ranked(self.items) == EXACT:
            return raw_hash(raw_at(self.items, at))
        return raw_at(self.hashes, at)

    @inner
    def keep_hash(self, at: int, hash: int) -> None:
        if raw_ranked(self.items) != EXACT:
            raw_put(self.hashes, at, hash)

    @inner
    def is_live(self, at: int) -> bool:
        return raw_text_byte(self.marks, at) == LIVE

    @inner
    def same_size(self, size: int) -> None:
        if len(self) != size:
            raise RuntimeError("Set changed size during iteration")

    @inner
    def next_spot(self, at: int) -> int:
        next = at + 1
        while next < self.slots:
            if self.is_live(next):
                return next
            next += 1
        return -1

    @inner
    def at_spot(self, at: int) -> borrow[T]:
        return raw_at(self.items, at)

    @inner
    def find(self, item: T, hash: int) -> int:
        mask = self.slots - 1
        first = hash & mask
        more = hash
        free = -1
        is_exact = raw_ranked(self.items) == EXACT
        while True:
            at = first
            last = first + 9 if first + 9 <= mask else first
            while at <= last:
                mark = raw_text_byte(self.marks, at)
                if mark == EMPTY:
                    return -1 - (at if free < 0 else free)
                if mark == GONE:
                    free = at
                elif (is_exact or raw_at(self.hashes, at) == hash) and raw_same(raw_at(self.items, at), item):
                    return at
                at += 1
            more = raw_unsigned_div(more, 32)
            first = next_slot(first, more) & mask

    @inner
    def has_like[Q](self, item: Q, hash: int) -> bool:
        mask = self.slots - 1
        first = hash & mask
        more = hash
        while True:
            at = first
            last = first + 9 if first + 9 <= mask else first
            while at <= last:
                mark = raw_text_byte(self.marks, at)
                if mark == EMPTY:
                    return False
                if mark == LIVE and self.hash_at(at) == hash and raw_at(self.items, at) == item:
                    return True
                at += 1
            more = raw_unsigned_div(more, 32)
            first = next_slot(first, more) & mask

    @inner
    def equals_like[Q](self, other: set[Q]) -> bool:
        if self.size != other.size:
            return False
        for item in other:
            if not self.has_like(item, raw_hash(item)):
                return False
        return True

    @inner
    def empty_slot(self, hash: int) -> int:
        mask = self.slots - 1
        first = hash & mask
        more = hash
        while True:
            at = first
            last = first + 9 if first + 9 <= mask else first
            while at <= last:
                if raw_text_byte(self.marks, at) == EMPTY:
                    return at
                at += 1
            more = raw_unsigned_div(more, 32)
            first = next_slot(first, more) & mask

    @inner
    def resize(self: inout[Self], least: int) -> None:
        slots = 8
        while slots <= least:
            slots *= 2
        if slots == 8 and self.slots == 8 and self.fill == self.size:
            return
        items = self.items
        hashes = self.hashes
        marks = self.marks
        before = self.slots
        self.items = raw_new(slots)
        is_exact = raw_ranked(items) == EXACT
        if not is_exact:
            self.hashes = raw_new(slots)
        self.marks = raw_text_new(slots)
        self.slots = slots
        self.fill = self.size
        for at in range(slots):
            raw_text_put(self.marks, at, EMPTY)
        for at in range(before):
            if raw_text_byte(marks, at) == LIVE:
                hash = raw_hash(raw_at(items, at)) if is_exact else raw_at(hashes, at)
                to = self.empty_slot(hash)
                raw_send(self.items, to, items, at, 1)
                self.keep_hash(to, hash)
                raw_text_put(self.marks, to, LIVE)
        raw_free(items)
        raw_free(hashes)

    @inner
    def grow(self: inout[Self]) -> None:
        self.resize(self.size * 2 if self.size > 50000 else self.size * 4)

    @inner
    def make_room(self: inout[Self], more: int) -> None:
        if self.slots == 0:
            self.resize(0)
        if (self.fill + more) * 5 >= (self.slots - 1) * 3:
            self.resize((self.size + more) * 2)

    def add(self: inout[Self], item: own[T]) -> None:
        if self.slots == 0:
            self.resize(0)
        hash = raw_hash(item)
        found = self.find(item, hash)
        if found >= 0:
            return
        at = -1 - found
        is_new = raw_text_byte(self.marks, at) == EMPTY
        raw_put(self.items, at, item)
        self.keep_hash(at, hash)
        raw_text_put(self.marks, at, LIVE)
        self.size += 1
        if is_new:
            self.fill += 1
            if self.fill * 5 >= (self.slots - 1) * 3:
                self.grow()

    @inner
    def take(self: inout[Self], at: int) -> T:
        raw_text_put(self.marks, at, GONE)
        self.size -= 1
        return raw_take(self.items, at)

    def __contains__(self, item: T) -> bool:
        return self.slots > 0 and self.find(item, raw_hash(item)) >= 0

    def discard(self: inout[Self], item: T) -> None:
        at = self.find(item, raw_hash(item)) if self.slots > 0 else -1
        if at >= 0:
            before = self.take(at)

    def remove(self: inout[Self], item: T) -> None:
        at = self.find(item, raw_hash(item)) if self.slots > 0 else -1
        if at < 0:
            raise KeyError(item)
        before = self.take(at)

    def pop(self: inout[Self]) -> T:
        if self.size == 0:
            raise KeyError("pop from an empty set")
        at = self.finger & (self.slots - 1)
        while not self.is_live(at):
            at = (at + 1) & (self.slots - 1)
        self.finger = at + 1
        return self.take(at)

    @inner
    @shares
    def folded(self) -> set[T]:
        again: set[T] = set()
        for item in self:
            again.add(item)
        return again

    @inner
    @shares
    def displayed(self) -> set[T]:
        again: set[T] = set()
        for item in self:
            again.add(item)
        return again.__copy__()

    def copy(self) -> set[T]:
        return self.__copy__()

    @shares
    def update(self: inout[Self], other: set[T]) -> None:
        if other.size == 0:
            return
        self.make_room(other.size)
        if self.fill > 0 or self.slots != other.slots or other.fill != other.size:
            for item in other:
                self.add(item)
            return
        for at in range(other.slots):
            if other.is_live(at):
                raw_put(self.items, at, raw_copy(raw_at(other.items, at)))
                self.keep_hash(at, other.hash_at(at))
                raw_text_put(self.marks, at, LIVE)
        self.size = other.size
        self.fill = other.size

    @inner
    def fill_set(self, out: inout[set[T]]) -> None:
        out.update(self)

    def difference_update(self: inout[Self], other: set[T]) -> None:
        for item in other:
            self.discard(item)
        if self.fill - self.size > (self.slots - 1) // 4:
            self.grow()

    @inner
    @shares
    def common(self, other: set[T]) -> set[T]:
        made: set[T] = set()
        for item in self:
            if item in other:
                made.add(item)
        return made

    @shares
    def intersection(self, other: set[T]) -> set[T]:
        return self.common(other) if other.size > self.size else other.common(self)

    @shares
    def intersection_update(self: inout[Self], other: set[T]) -> None:
        made = self.intersection(other)
        self.items, made.items = made.items, self.items
        self.hashes, made.hashes = made.hashes, self.hashes
        self.marks, made.marks = made.marks, self.marks
        self.slots, made.slots = made.slots, self.slots
        self.fill, made.fill = made.fill, self.fill
        self.size, made.size = made.size, self.size

    @shares
    def union(self, other: set[T]) -> set[T]:
        made = self.__copy__()
        made.update(other)
        return made

    @shares
    def difference(self, other: set[T]) -> set[T]:
        if self.size // 4 > other.size:
            left = self.__copy__()
            left.difference_update(other)
            return left
        made: set[T] = set()
        for item in self:
            if item not in other:
                made.add(item)
        return made

    @shares
    def symmetric_difference_update(self: inout[Self], other: set[T]) -> None:
        for item in other:
            if item in self:
                self.discard(item)
            else:
                self.add(item)

    @shares
    def symmetric_difference(self, other: set[T]) -> set[T]:
        made = other.__copy__()
        made.symmetric_difference_update(self)
        return made

    @shares
    def __or__(self, other: set[T]) -> set[T]:
        return self.union(other)

    @shares
    def __and__(self, other: set[T]) -> set[T]:
        return self.intersection(other)

    @shares
    def __sub__(self, other: set[T]) -> set[T]:
        return self.difference(other)

    @shares
    def __xor__(self, other: set[T]) -> set[T]:
        return self.symmetric_difference(other)

    @shares
    def __ior__(self: inout[Self], other: set[T]) -> None:
        self.update(other)

    def __iand__(self: inout[Self], other: set[T]) -> None:
        self.intersection_update(other)

    def __isub__(self: inout[Self], other: set[T]) -> None:
        self.difference_update(other)

    def __ixor__(self: inout[Self], other: set[T]) -> None:
        self.symmetric_difference_update(other)

    def issubset(self, other: set[T]) -> bool:
        if self.size > other.size:
            return False
        for item in self:
            if item not in other:
                return False
        return True

    def issuperset(self, other: set[T]) -> bool:
        return other.issubset(self)

    @steps
    def isdisjoint(self, other: set[T]) -> bool:
        for item in self:
            if item in other:
                return False
        return True

    def __eq__(self, other: set[T]) -> bool:
        return self.size == other.size and self.issubset(other)

    def __le__(self, other: set[T]) -> bool:
        return self.issubset(other)

    def __lt__(self, other: set[T]) -> bool:
        return self.size < other.size and self.issubset(other)

    def __ge__(self, other: set[T]) -> bool:
        return other.issubset(self)

    def __gt__(self, other: set[T]) -> bool:
        return other.size < self.size and other.issubset(self)

    @inner
    def __show__(self, out: inout[TextMaker]) -> None:
        if self.size == 0:
            out.add("set()")
            return
        is_first = True
        for item in self:
            out.add("{" if is_first else ", ")
            is_first = False
            raw_show(item, out)
        out.add("}")


def next_slot(first: int, more: int) -> int:
    return raw_wrap_add(raw_wrap_mul(first, 5), raw_wrap_add(more, 1))


def raw_mix(n: int) -> int: ...


def text_hash(text: str) -> int: ...


@inner
def float_hash(x: float) -> int: ...


def spread(hash: int) -> int:
    mixed = raw_mix(hash)
    return mixed ^ mixed >> 32


def hash_int(n: int) -> int:
    if n < 0:
        left = -(n + 1) % 2305843009213693951 + 1
        return -2 if left == 1 else 0 if left == 2305843009213693951 else -left
    return n if n < 2305843009213693951 else n % 2305843009213693951


def hash_float(x: float) -> int:
    return float_hash(x)


def hash_bool(value: bool) -> int:
    return 1 if value else 0


def hash_str(text: str) -> int:
    return text_hash(text) & 9223372036854775807


def hash_given(hash: int) -> int:
    return -2 if hash == -1 else hash


def hash_more(before: int, hash: int) -> int:
    whole = raw_wrap_add(before, raw_wrap_mul(hash, -4417276706812531889))
    turned = raw_wrap_mul(whole, 2147483648) | raw_unsigned_div(whole, 8589934592)
    return raw_wrap_mul(turned, -7046029288634856825)


def hash_done(whole: int, count: int) -> int:
    hash = raw_wrap_add(whole, count ^ 2870177450013471926)
    return 1546275796 if hash == -1 else hash
