from typing import Self

from typethon import borrow, inout, own

__all__ = ["dict"]


class dict[K, V]:
    def __init__(self) -> None:
        self.keys_at: Raw[K] = raw_none()
        self.values_at: Raw[V] = raw_none()
        self.hashes: Raw[int] = raw_none()
        self.index: Raw[int] = raw_none()
        self.used: int = 0
        self.left: int = 0
        self.size: int = 0
        self.slots: int = 0

    @inner
    def __del__(self: inout[Self]) -> None:
        self.clear()

    @inner
    def __copy__(self) -> dict[K, V]:
        made: dict[K, V] = dict()
        made.refill(self)
        return made

    @inner
    def refill(self: inout[Self], other: Self) -> None:
        for at in range(other.used):
            if raw_at(other.hashes, at) != -1:
                key = raw_copy(raw_at(other.keys_at, at))
                self.add(key, raw_at(other.hashes, at), raw_copy(raw_at(other.values_at, at)))

    def __len__(self) -> int:
        return self.size

    def clear(self: inout[Self]) -> None:
        keys = self.keys_at
        values = self.values_at
        hashes = self.hashes
        used = self.used
        raw_free(self.index)
        self.keys_at = raw_none()
        self.values_at = raw_none()
        self.hashes = raw_none()
        self.index = raw_none()
        self.used = 0
        self.left = 0
        self.size = 0
        self.slots = 0
        for at in range(used):
            if raw_at(hashes, at) != -1:
                raw_drop(keys, at)
                raw_drop(values, at)
        raw_free(keys)
        raw_free(values)
        raw_free(hashes)

    @inner
    def same_size(self, size: int) -> None:
        if len(self) != size:
            raise RuntimeError("dictionary changed size during iteration")

    @inner
    def next_spot(self, at: int) -> int:
        next = at + 1
        while next < self.used:
            if raw_at(self.hashes, next) != -1:
                return next
            next += 1
        return -1

    @inner
    def spot_before(self, at: int) -> int:
        next = (self.used if at < 0 else at) - 1
        while next >= 0:
            if raw_at(self.hashes, next) != -1:
                return next
            next -= 1
        return -1

    @inner
    def at_spot(self, at: int) -> borrow[K]:
        return raw_at(self.keys_at, at)

    @inner
    def value_at(self, at: int) -> borrow[V]:
        return raw_at(self.values_at, at)

    @inner
    def find(self, key: K, hash: int) -> int:
        if self.size == 0:
            return -1
        slot = spread(hash) & (self.slots - 1)
        is_exact = raw_ranked(self.keys_at) == 3
        while True:
            at = raw_half(self.index, slot)
            if at == -1:
                return -1
            if at >= 0 and (is_exact or raw_at(self.hashes, at) == hash) and raw_same(raw_at(self.keys_at, at), key):
                return at
            slot = (slot + 1) & (self.slots - 1)

    @inner
    def find_like[Q](self, key: Q, hash: int) -> int:
        if self.size == 0:
            return -1
        slot = spread(hash) & (self.slots - 1)
        while True:
            at = raw_half(self.index, slot)
            if at == -1:
                return -1
            if at >= 0 and raw_at(self.hashes, at) == hash and raw_at(self.keys_at, at) == key:
                return at
            slot = (slot + 1) & (self.slots - 1)

    @inner
    def equals_like[Q, W](self, other: dict[Q, W]) -> bool:
        if self.size != other.size:
            return False
        for at in range(other.used):
            if raw_at(other.hashes, at) != -1:
                key = raw_at(other.keys_at, at)
                also = self.find_like(key, raw_hash(key))
                if also < 0 or raw_at(self.values_at, also) != raw_at(other.values_at, at):
                    return False
        return True

    @inner
    def rebuild(self: inout[Self]) -> None:
        slots = 8
        while slots * 2 < (self.size + 1) * 4:
            slots *= 2
        room = slots // 3 * 2
        if room > 2147483647:
            raise MemoryError()
        keys: Raw[K] = raw_new(room)
        values: Raw[V] = raw_new(room)
        hashes: Raw[int] = raw_new(room)
        to = 0
        for at in range(self.used):
            if raw_at(self.hashes, at) != -1:
                raw_send(keys, to, self.keys_at, at, 1)
                raw_send(values, to, self.values_at, at, 1)
                raw_send(hashes, to, self.hashes, at, 1)
                to += 1
        raw_free(self.keys_at)
        raw_free(self.values_at)
        raw_free(self.hashes)
        self.keys_at = keys
        self.values_at = values
        self.hashes = hashes
        self.used = to
        self.left = room - to
        raw_free(self.index)
        self.index = raw_new(slots // 2)
        self.slots = slots
        for slot in range(slots // 2):
            raw_put(self.index, slot, -1)
        for at in range(to):
            self.note(raw_at(hashes, at), at)

    @inner
    def note(self, hash: int, at: int) -> None:
        slot = spread(hash) & (self.slots - 1)
        while raw_half(self.index, slot) != -1:
            slot = (slot + 1) & (self.slots - 1)
        raw_half_put(self.index, slot, at)

    @inner
    def add(self: inout[Self], key: own[K], hash: int, value: own[V]) -> int:
        if self.left == 0:
            self.rebuild()
        at = self.used
        raw_put(self.keys_at, at, key)
        raw_put(self.values_at, at, value)
        raw_put(self.hashes, at, hash)
        self.note(hash, at)
        self.used += 1
        self.left -= 1
        self.size += 1
        return at

    @inner
    def take(self: inout[Self], at: int) -> V:
        slot = spread(raw_at(self.hashes, at)) & (self.slots - 1)
        while raw_half(self.index, slot) != at:
            slot = (slot + 1) & (self.slots - 1)
        raw_half_put(self.index, slot, -2)
        raw_put(self.hashes, at, -1)
        self.size -= 1
        key = raw_take(self.keys_at, at)
        return raw_take(self.values_at, at)

    def __getitem__(self, key: K) -> borrow[V]:
        at = self.find(key, raw_hash(key))
        if at < 0:
            raise KeyError(key)
        return raw_at(self.values_at, at)

    @inner
    def known_value(self, key: K) -> borrow[V]:
        return raw_at(self.values_at, self.place_of(key))

    @inner
    def place_of(self, key: K) -> int:
        at = self.find(key, raw_hash(key))
        if at < 0:
            raise KeyError(key)
        return at

    def __setitem__(self: inout[Self], key: own[K], value: own[V]) -> None:
        hashed = raw_hash(key)
        at = self.find(key, hashed)
        if at < 0:
            self.add(key, hashed, value)
            return
        before = raw_take(self.values_at, at)
        raw_put(self.values_at, at, value)

    def __delitem__(self: inout[Self], key: K) -> None:
        at = self.find(key, raw_hash(key))
        if at < 0:
            raise KeyError(key)
        self.take(at)

    def __contains__(self, key: K) -> bool:
        return self.find(key, raw_hash(key)) >= 0

    def setdefault(self: inout[Self], key: own[K], value: own[V]) -> borrow[V]:
        hashed = raw_hash(key)
        at = self.find(key, hashed)
        if at < 0:
            at = self.add(key, hashed, value)
        return raw_at(self.values_at, at)

    @inner
    def own_items(self: own[Self]) -> list[tuple[K, V]]:
        made: list[tuple[K, V]] = list()
        made.reserve(self.size)
        for at in range(self.used):
            if raw_at(self.hashes, at) != -1:
                raw_put(self.hashes, at, -1)
                key = raw_take(self.keys_at, at)
                made.append((key, raw_take(self.values_at, at)))
        return made

    @inner
    def owned_items(self) -> dict[Unlent[K], Unlent[V]]:
        made: dict[Unlent[K], Unlent[V]] = dict()
        for key in self:
            value = self[key]
            made[raw_copy(key)] = raw_copy(value)
        raw_own(raw_spot(made))
        return made

    def get__1(self, key: K) -> To[V | None]:
        at = self.find(key, raw_hash(key))
        if at < 0:
            return None
        return raw_at(self.values_at, at)

    def get__2(self, key: K, other: V) -> To[V]:
        at = self.find(key, raw_hash(key))
        if at < 0:
            return other
        return raw_at(self.values_at, at)

    def pop__1(self: inout[Self], key: K) -> V:
        at = self.find(key, raw_hash(key))
        if at < 0:
            raise KeyError(key)
        return self.take(at)

    def pop__2(self: inout[Self], key: K, other: own[V]) -> V:
        at = self.find(key, raw_hash(key))
        if at < 0:
            return other
        return self.take(at)

    def pop__none(self: inout[Self], key: K) -> V | None:
        at = self.find(key, raw_hash(key))
        if at < 0:
            return None
        return self.take(at)

    @shares
    def get__other[W](self, key: K, other: W) -> Lent[V | W]:
        at = self.find(key, raw_hash(key))
        if at < 0:
            return other
        return raw_at(self.values_at, at)

    def popitem(self: inout[Self]) -> tuple[K, V]:
        at = self.used - 1
        while at >= 0 and raw_at(self.hashes, at) == -1:
            at -= 1
        if at < 0:
            raise KeyError("popitem(): dictionary is empty")
        key = raw_copy(raw_at(self.keys_at, at))
        value = self.take(at)
        self.used = at
        return key, value

    def copy(self) -> dict[K, V]:
        return self.__copy__()

    @shares
    def update(self: inout[Self], other: dict[K, V]) -> None:
        for at in range(other.used):
            if raw_at(other.hashes, at) != -1:
                self[raw_at(other.keys_at, at)] = raw_at(other.values_at, at)

    @inner
    def fill_set(self, out: inout[set[K]]) -> None:
        out.make_room(self.size)
        for at in range(self.used):
            if raw_at(self.hashes, at) != -1:
                out.add(raw_copy(raw_at(self.keys_at, at)))

    @inner
    def own_update(self: inout[Self], other: own[dict[K, V]]) -> None:
        for at in range(other.used):
            if raw_at(other.hashes, at) != -1:
                raw_put(other.hashes, at, -1)
                key = raw_take(other.keys_at, at)
                self[key] = raw_take(other.values_at, at)

    @shares
    def __or__(self, other: dict[K, V]) -> dict[K, V]:
        made = self.__copy__()
        made.update(other)
        return made

    @inner
    def own___or__(self: own[Self], other: own[dict[K, V]]) -> dict[K, V]:
        self.own_update(other)
        return self

    @shares
    def __ior__(self: inout[Self], other: dict[K, V]) -> None:
        self.update(other)

    @inner
    def own___ior__(self: inout[Self], other: own[dict[K, V]]) -> None:
        self.own_update(other)

    def __eq__(self, other: Self) -> bool:
        if self.size != other.size:
            return False
        for at in range(self.used):
            if raw_at(self.hashes, at) != -1:
                also = other.find(raw_at(self.keys_at, at), raw_at(self.hashes, at))
                if also < 0 or not raw_same(raw_at(self.values_at, at), raw_at(other.values_at, also)):
                    return False
        return True

    @inner
    def __show__(self, out: inout[TextMaker]) -> None:
        out.add("{")
        is_first = True
        for at in range(self.used):
            if raw_at(self.hashes, at) != -1:
                if not is_first:
                    out.add(", ")
                is_first = False
                raw_show(raw_at(self.keys_at, at), out)
                out.add(": ")
                raw_show(raw_at(self.values_at, at), out)
        out.add("}")


def keys_and[K, V, W](left: dict[K, V], right: dict[K, W]) -> set[K]:
    made: set[K] = set()
    if right.size > left.size:
        for key in left:
            if key in right:
                made.add(raw_copy(key))
        return made
    for key in right:
        if key in left:
            made.add(raw_copy(key))
    return made


def keys_and_set[K, V](left: dict[K, V], right: set[K], is_frozen: bool) -> set[K]:
    made: set[K] = set()
    if not is_frozen and len(right) >= left.size:
        for key in left:
            if key in right:
                made.add(raw_copy(key))
        return made
    for key in right:
        if key in left:
            made.add(raw_copy(key))
    return made


def keys_or[K, V](left: set[K], right: dict[K, V]) -> set[K]:
    made = left.copy()
    for key in right:
        made.add(raw_copy(key))
    return made


def keys_sub[K, V](left: set[K], right: dict[K, V]) -> set[K]:
    made = left.copy()
    for key in right:
        made.discard(key)
    return made


def keys_xor[K, V](left: set[K], right: dict[K, V]) -> set[K]:
    other: set[K] = set()
    for key in right:
        other.add(raw_copy(key))
    made = left.copy()
    made.symmetric_difference_update(other)
    return made


def set_xor[K](left: set[K], right: set[K]) -> set[K]:
    made = left.copy()
    made.symmetric_difference_update(right)
    return made
