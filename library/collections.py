from collections.abc import Callable, Iterable, Iterator
from typing import Self

from typethon import borrow, inout, own

__all__ = ["ChainMap", "Counter", "OrderedDict", "defaultdict", "deque"]
__lacks__ = {
    "UserDict": "keep a `dict` in a field, or extend `MutableMapping[K, V]` of `collections.abc`",
    "UserList": "keep a `list` in a field, or extend `MutableSequence[T]` of `collections.abc`",
    "UserString": "keep a `str` in a field",
    "namedtuple": "write `class Point(NamedTuple): ...` of `typing`, whose fields have types",
}


@apart
class OrderedDict[K, V](dict[K, V]):
    @inner
    def __copy__(self) -> OrderedDict[K, V]:
        made: OrderedDict[K, V] = OrderedDict()
        made.refill(self)
        return made

    def copy(self) -> OrderedDict[K, V]:
        return self.__copy__()

    def popitem(self: inout[Self], last: bool = True) -> tuple[K, V]:
        at = self.spot_before(-1) if last else self.next_spot(-1)
        if at < 0:
            raise KeyError("dictionary is empty")
        key = raw_copy(raw_at(self.keys_at, at))
        return key, self.take(at)

    def move_to_end(self: inout[Self], key: K, last: bool = True) -> None:
        at = self.find(key, raw_hash(key))
        if at < 0:
            raise KeyError(key)
        hashed = raw_at(self.hashes, at)
        moved = raw_copy(raw_at(self.keys_at, at))
        value = self.take(at)
        if last:
            self.add(moved, hashed, value)
            return
        rest: OrderedDict[K, V] = OrderedDict()
        rest.add(moved, hashed, value)
        rest.pour(self)
        exchanged(self, rest)

    @inner
    def pour(self: inout[Self], other: inout[Self]) -> None:
        for at in range(other.used):
            if raw_at(other.hashes, at) != -1:
                hashed = raw_at(other.hashes, at)
                raw_put(other.hashes, at, -1)
                key = raw_take(other.keys_at, at)
                self.add(key, hashed, raw_take(other.values_at, at))
        other.size = 0

    @inner
    def has_order_of(self, other: Self) -> bool:
        theirs = -1
        for at in range(self.used):
            if raw_at(self.hashes, at) != -1:
                theirs = other.next_spot(theirs)
                if not raw_same(raw_at(self.keys_at, at), raw_at(other.keys_at, theirs)):
                    return False
                if not raw_same(raw_at(self.values_at, at), raw_at(other.values_at, theirs)):
                    return False
        return True

    def __eq__(self, other: Self) -> bool:
        return self.size == other.size and self.has_order_of(other)

    @inner
    def __show__(self, out: inout[TextMaker]) -> None:
        out.add("OrderedDict(")
        if self.size > 0:
            super().__show__(out)
        out.add(")")


def OrderedDict__1[K, V](items: Iterable[tuple[K, V]]) -> OrderedDict[K, V]:
    made: OrderedDict[K, V] = OrderedDict()
    for key, value in items:
        made[key] = value
    return made


def OrderedDict__1_table[K, V](items: dict[K, V]) -> OrderedDict[K, V]:
    made: OrderedDict[K, V] = OrderedDict()
    for key in items:
        made[raw_copy(key)] = raw_copy(items[key])
    return made


@apart
class Counter[T](dict[T, int]):
    @inner
    def __copy__(self) -> Counter[T]:
        made: Counter[T] = Counter()
        made.refill(self)
        return made

    def copy(self) -> Counter[T]:
        return self.__copy__()

    @inner
    def count_of(self, key: T) -> int:
        at = self.find(key, raw_hash(key))
        return 0 if at < 0 else raw_at(self.values_at, at)

    @inner
    def tell(self: inout[Self], key: own[T], count: int) -> None:
        hashed = raw_hash(key)
        at = self.find(key, hashed)
        if at < 0:
            self.add(key, hashed, count)
        else:
            raw_put(self.values_at, at, raw_at(self.values_at, at) + count)

    def __getitem__(self, key: T) -> int:
        return self.count_of(key)

    def __delitem__(self: inout[Self], key: T) -> None:
        at = self.find(key, raw_hash(key))
        if at >= 0:
            self.take(at)

    def update(self: inout[Self], items: Iterable[T]) -> None:
        for item in items:
            self.tell(item, 1)

    @inner
    def update_table(self: inout[Self], items: dict[T, int]) -> None:
        for at in range(items.used):
            if raw_at(items.hashes, at) != -1:
                self.tell(raw_copy(raw_at(items.keys_at, at)), raw_at(items.values_at, at))

    @inner
    def update_same(self: inout[Self], items: Self) -> None:
        for at in range(items.used):
            if raw_at(items.hashes, at) != -1:
                self.tell(raw_copy(raw_at(items.keys_at, at)), raw_at(items.values_at, at))

    def subtract(self: inout[Self], items: Iterable[T]) -> None:
        for item in items:
            self.tell(item, -1)

    @inner
    def subtract_table(self: inout[Self], items: dict[T, int]) -> None:
        for at in range(items.used):
            if raw_at(items.hashes, at) != -1:
                self.tell(raw_copy(raw_at(items.keys_at, at)), -raw_at(items.values_at, at))

    @inner
    def subtract_same(self: inout[Self], items: Self) -> None:
        for at in range(items.used):
            if raw_at(items.hashes, at) != -1:
                self.tell(raw_copy(raw_at(items.keys_at, at)), -raw_at(items.values_at, at))

    def total(self) -> int:
        count = 0
        for at in range(self.used):
            if raw_at(self.hashes, at) != -1:
                count += raw_at(self.values_at, at)
        return count

    def most_common(self, n: int | None = None) -> list[tuple[T, int]]:
        pairs: list[tuple[T, int]] = []
        for at in range(self.used):
            if raw_at(self.hashes, at) != -1:
                pairs.append((raw_copy(raw_at(self.keys_at, at)), raw_at(self.values_at, at)))
        pairs.sort(key=lambda pair: pair[1], reverse=True)
        if n is not None:
            del pairs[max(n, 0) :]
        return pairs

    def elements(self) -> Iterator[T]:
        for at in range(self.used):
            if raw_at(self.hashes, at) != -1:
                for _ in range(raw_at(self.values_at, at)):
                    yield raw_copy(raw_at(self.keys_at, at))

    @inner
    def joined(self, other: Self, how: int) -> Counter[T]:
        made: Counter[T] = Counter()
        for at in range(self.used):
            if raw_at(self.hashes, at) != -1:
                mine = raw_at(self.values_at, at)
                count = counted(mine, other.count_of(raw_at(self.keys_at, at)), how)
                if count > 0:
                    made.tell(raw_copy(raw_at(self.keys_at, at)), count)
        for at in range(other.used):
            if raw_at(other.hashes, at) != -1 and self.find(raw_at(other.keys_at, at), raw_at(other.hashes, at)) < 0:
                count = counted(0, raw_at(other.values_at, at), how)
                if count > 0:
                    made.tell(raw_copy(raw_at(other.keys_at, at)), count)
        return made

    def __add__(self, other: Self) -> Counter[T]:
        return self.joined(other, 0)

    def __sub__(self, other: Self) -> Counter[T]:
        return self.joined(other, 1)

    def __or__(self, other: Self) -> Counter[T]:
        return self.joined(other, 2)

    def __and__(self, other: Self) -> Counter[T]:
        return self.joined(other, 3)

    def __pos__(self) -> Counter[T]:
        nothing: Counter[T] = Counter()
        return self.joined(nothing, 0)

    def __neg__(self) -> Counter[T]:
        nothing: Counter[T] = Counter()
        return nothing.joined(self, 1)

    def __iadd__(self: inout[Self], other: Self) -> None:
        exchanged(self, self.joined(other, 0))

    def __isub__(self: inout[Self], other: Self) -> None:
        exchanged(self, self.joined(other, 1))

    def __ior__(self: inout[Self], other: Self) -> None:
        exchanged(self, self.joined(other, 2))

    def __iand__(self: inout[Self], other: Self) -> None:
        exchanged(self, self.joined(other, 3))

    @inner
    def is_within(self, other: Self, is_same: bool) -> bool:
        for at in range(self.used):
            if raw_at(self.hashes, at) != -1:
                mine = raw_at(self.values_at, at)
                theirs = other.count_of(raw_at(self.keys_at, at))
                if mine > theirs or is_same and mine != theirs:
                    return False
        for at in range(other.used):
            if raw_at(other.hashes, at) != -1:
                theirs = raw_at(other.values_at, at)
                mine = self.count_of(raw_at(other.keys_at, at))
                if mine > theirs or is_same and mine != theirs:
                    return False
        return True

    def __eq__(self, other: Self) -> bool:
        return self.is_within(other, True)

    def __le__(self, other: Self) -> bool:
        return self.is_within(other, False)

    def __lt__(self, other: Self) -> bool:
        return self.is_within(other, False) and not self.is_within(other, True)

    def __ge__(self, other: Self) -> bool:
        return other.is_within(self, False)

    def __gt__(self, other: Self) -> bool:
        return other.is_within(self, False) and not self.is_within(other, True)

    @inner
    def __show__(self, out: inout[TextMaker]) -> None:
        out.add("Counter(")
        if self.size > 0:
            is_first = True
            out.add("{")
            for key, count in self.most_common():
                out.add("" if is_first else ", ")
                is_first = False
                raw_show(key, out)
                out.add(": ")
                raw_show(count, out)
            out.add("}")
        out.add(")")


def counted(left: int, right: int, how: int) -> int:
    if how == 0:
        return left + right
    if how == 1:
        return left - right
    return max(left, right) if how == 2 else min(left, right)


def Counter__1[T](items: Iterable[T]) -> Counter[T]:
    made: Counter[T] = Counter()
    for item in items:
        made.tell(item, 1)
    return made


def Counter__1_table[T](items: dict[T, int]) -> Counter[T]:
    made: Counter[T] = Counter()
    for key in items:
        made.tell(raw_copy(key), items[key])
    return made


@apart
class defaultdict[K, V](dict[K, V]):
    def __init__(self, default_factory: own[Callable[[], V]]) -> None:
        super().__init__()
        self.default_factory: Callable[[], V] = default_factory

    @inner
    def __copy__(self) -> defaultdict[K, V]:
        made: defaultdict[K, V] = defaultdict(raw_copy(self.default_factory))
        made.refill(self)
        return made

    def copy(self) -> defaultdict[K, V]:
        return self.__copy__()

    def __getitem__(self: inout[Self], key: own[K]) -> borrow[V]:
        hashed = raw_hash(key)
        at = self.find(key, hashed)
        if at < 0:
            value = self.default_factory()
            at = self.add(key, hashed, value)
        return raw_at(self.values_at, at)

    @inner
    def __show__(self, out: inout[TextMaker]) -> None:
        out.add(f"defaultdict(<class '{raw_name(self.values_at)}'>, ")
        super().__show__(out)
        out.add(")")


class deque[T]:
    def __init__(self, *, maxlen: int | None = None) -> None:
        if maxlen is not None and maxlen < 0:
            raise ValueError("maxlen must be non-negative")
        self.items: Raw[T] = raw_none()
        self.start: int = 0
        self.size: int = 0
        self.room: int = 0
        self.most: int = -1 if maxlen is None else maxlen

    @inner
    def __del__(self: inout[Self]) -> None:
        self.clear()

    @inner
    def __copy__(self) -> deque[T]:
        made: deque[T] = deque()
        made.most = self.most
        for at in range(self.size):
            made.append(raw_copy(raw_at(self.items, self.spot(at))))
        return made

    def copy(self) -> deque[T]:
        return self.__copy__()

    @inner
    def own_items(self: own[Self]) -> list[T]:
        made: list[T] = []
        made.reserve(self.size)
        while self.size > 0:
            made.append(self.popleft())
        return made

    @property
    def maxlen(self) -> int | None:
        return None if self.most < 0 else self.most

    def __len__(self) -> int:
        return self.size

    @inner
    def spot(self, at: int) -> int:
        return (self.start + at) & (self.room - 1)

    @rare
    @inner
    def grow(self: inout[Self]) -> None:
        room = max(self.room * 2, 8)
        items: Raw[T] = raw_new(room)
        first = min(self.size, self.room - self.start)
        raw_send(items, 0, self.items, self.start, first)
        raw_send(items, first, self.items, 0, self.size - first)
        raw_free(self.items)
        self.items = items
        self.start = 0
        self.room = room

    def append(self: inout[Self], item: own[T]) -> None:
        if self.size == self.most:
            if self.most == 0:
                return
            before = self.popleft()
        if self.size == self.room:
            self.grow()
        raw_put(self.items, self.spot(self.size), item)
        self.size += 1

    def appendleft(self: inout[Self], item: own[T]) -> None:
        if self.size == self.most:
            if self.most == 0:
                return
            before = self.pop()
        if self.size == self.room:
            self.grow()
        self.start = self.spot(-1)
        raw_put(self.items, self.start, item)
        self.size += 1

    def pop(self: inout[Self]) -> T:
        if self.size == 0:
            raise IndexError("pop from an empty deque")
        self.size -= 1
        return raw_take(self.items, self.spot(self.size))

    def popleft(self: inout[Self]) -> T:
        if self.size == 0:
            raise IndexError("pop from an empty deque")
        at = self.start
        self.start = self.spot(1)
        self.size -= 1
        return raw_take(self.items, at)

    def extend(self: inout[Self], items: Iterable[T]) -> None:
        for item in items:
            self.append(item)

    def extendleft(self: inout[Self], items: Iterable[T]) -> None:
        for item in items:
            self.appendleft(item)

    def __iadd__(self: inout[Self], items: Iterable[T]) -> None:
        for item in items:
            self.append(item)

    def __add__(self, other: Self) -> deque[T]:
        made = self.__copy__()
        for at in range(other.size):
            made.append(raw_copy(raw_at(other.items, other.spot(at))))
        return made

    def __mul__(self, count: int) -> deque[T]:
        made: deque[T] = deque()
        made.most = self.most
        for _ in range(count):
            for at in range(self.size):
                made.append(raw_copy(raw_at(self.items, self.spot(at))))
        return made

    def clear(self: inout[Self]) -> None:
        items = self.items
        start = self.start
        size = self.size
        room = self.room
        self.items = raw_none()
        self.start = 0
        self.size = 0
        self.room = 0
        for at in range(size):
            raw_drop(items, (start + at) & (room - 1))
        raw_free(items)

    def rotate(self: inout[Self], n: int = 1) -> None:
        if self.size < 2:
            return
        steps = n % self.size
        if steps * 2 <= self.size:
            for _ in range(steps):
                self.size -= 1
                last = self.spot(self.size)
                self.start = self.spot(-1)
                raw_move(self.items, self.start, last, 1)
                self.size += 1
            return
        for _ in range(self.size - steps):
            raw_move(self.items, self.spot(self.size), self.start, 1)
            self.start = self.spot(1)

    def reverse(self: inout[Self]) -> None:
        low = 0
        high = self.size - 1
        while low < high:
            item = raw_take(self.items, self.spot(low))
            raw_move(self.items, self.spot(low), self.spot(high), 1)
            raw_put(self.items, self.spot(high), item)
            low += 1
            high -= 1

    @inner
    def next_spot(self, at: int) -> int:
        return at + 1 if at + 1 < self.size else -1

    @inner
    def at_spot(self, at: int) -> borrow[T]:
        return raw_at(self.items, self.spot(at))

    @inner
    def spots(self) -> int:
        return self.size

    @inner
    def place_of(self, at: int) -> int:
        place = at + self.size if at < 0 else at
        if place < 0 or place >= self.size:
            raise IndexError("deque index out of range")
        return place

    def __getitem__(self, at: int) -> borrow[T]:
        return raw_at(self.items, self.spot(self.place_of(at)))

    def __setitem__(self: inout[Self], at: int, item: own[T]) -> None:
        place = self.spot(self.place_of(at))
        before = raw_take(self.items, place)
        raw_put(self.items, place, item)

    def __delitem__(self: inout[Self], at: int) -> None:
        self.taken(self.place_of(at))

    @inner
    def taken(self: inout[Self], at: int) -> T:
        item = raw_take(self.items, self.spot(at))
        for place in range(at, self.size - 1):
            raw_move(self.items, self.spot(place), self.spot(place + 1), 1)
        self.size -= 1
        return item

    def insert(self: inout[Self], at: int, item: own[T]) -> None:
        if self.size == self.most:
            raise IndexError("deque already at its maximum size")
        place = max(at + self.size, 0) if at < 0 else min(at, self.size)
        if self.size == self.room:
            self.grow()
        for other in range(self.size, place, -1):
            raw_move(self.items, self.spot(other), self.spot(other - 1), 1)
        raw_put(self.items, self.spot(place), item)
        self.size += 1

    @inner
    def find(self, item: T, start: int) -> int:
        for at in range(start, self.size):
            if raw_same(raw_at(self.items, self.spot(at)), item):
                return at
        return -1

    def __contains__(self, item: T) -> bool:
        return self.find(item, 0) >= 0

    def count(self, item: T) -> int:
        found = 0
        for at in range(self.size):
            if raw_same(raw_at(self.items, self.spot(at)), item):
                found += 1
        return found

    def index(self, item: T, start: int = 0, stop: int = 9223372036854775807) -> int:
        first = max(start + self.size, 0) if start < 0 else start
        last = stop + self.size if stop < 0 else stop
        at = self.find(item, first)
        if at < 0 or at >= last:
            raise ValueError("deque.index(x): x not in deque")
        return at

    def remove(self: inout[Self], item: T) -> None:
        at = self.find(item, 0)
        if at < 0:
            raise ValueError("deque.remove(x): x not in deque")
        self.taken(at)

    def __eq__(self, other: Self) -> bool:
        if self.size != other.size:
            return False
        for at in range(self.size):
            if not raw_same(raw_at(self.items, self.spot(at)), raw_at(other.items, other.spot(at))):
                return False
        return True

    @inner
    def __show__(self, out: inout[TextMaker]) -> None:
        out.add("deque([")
        for at in range(self.size):
            if at > 0:
                out.add(", ")
            raw_show(raw_at(self.items, self.spot(at)), out)
        out.add("]")
        if self.most >= 0:
            out.add(f", maxlen={self.most}")
        out.add(")")


def deque__1[T](iterable: Iterable[T], maxlen: int | None = None) -> deque[T]:
    made: deque[T] = deque(maxlen=maxlen)
    for item in iterable:
        made.append(item)
    return made


def deque__2[T](iterable: Iterable[T], maxlen: int | None) -> deque[T]:
    return deque__1(iterable, maxlen)


def deque__1_maxlen[T](iterable: Iterable[T], maxlen: int | None) -> deque[T]:
    return deque__1(iterable, maxlen)


def defaultdict__2[K, V](default_factory: own[Callable[[], V]], items: dict[K, V]) -> defaultdict[K, V]:
    made: defaultdict[K, V] = defaultdict(default_factory)
    for key in items:
        made[raw_copy(key)] = raw_copy(items[key])
    return made


@apart
class ChainMap[K, V](MutableMappingLent[K, V]):
    maps: list[dict[K, V]]

    def __init__(self) -> None:
        first: dict[K, V] = {}
        self.maps = [first]

    def __getitem__(self, key: K) -> borrow[V]:
        for at in range(len(self.maps)):
            if key in self.maps[at]:
                return self.maps[at][key]
        raise KeyError(key)

    def __contains__(self, key: K) -> bool:
        for one in self.maps:
            if key in one:
                return True
        return False

    def __setitem__(self: inout[Self], key: own[K], value: own[V]) -> None:
        self.maps[0][key] = value

    def __delitem__(self: inout[Self], key: K) -> None:
        if key not in self.maps[0]:
            raise KeyError(f"Key not found in the first mapping: {key!r}")
        del self.maps[0][key]

    def pop__1(self: inout[Self], key: K) -> V:
        if key not in self.maps[0]:
            raise KeyError(f"Key not found in the first mapping: {key!r}")
        return self.maps[0].pop(key)

    def pop__2(self: inout[Self], key: K, default: own[V]) -> V:
        return self.maps[0].pop(key, default)

    def pop__none(self: inout[Self], key: K) -> V | None:
        return self.maps[0].pop(key, None)

    def popitem(self: inout[Self]) -> tuple[K, V]:
        if not self.maps[0]:
            raise KeyError("No keys found in the first mapping.")
        return self.maps[0].popitem()

    def clear(self: inout[Self]) -> None:
        self.maps[0].clear()

    @inner
    def order(self) -> dict[K, bool]:
        seen: dict[K, bool] = {}
        for at in range(len(self.maps) - 1, -1, -1):
            for key in self.maps[at]:
                seen[raw_copy(key)] = True
        return seen

    def __len__(self) -> int:
        return len(self.order())

    def __iter__(self) -> Iterator[K]:
        for key in self.order():
            yield raw_copy(key)

    def new_child(self: own[Self], m: own[dict[K, V] | None] = None) -> ChainMap[K, V]:
        first: dict[K, V] = {}
        self.maps.insert(0, first if m is None else m)
        return self

    @property
    def parents(self: own[Self]) -> ChainMap[K, V]:
        self.maps.pop(0)
        if not self.maps:
            first: dict[K, V] = {}
            self.maps.append(first)
        return self

    def __eq__(self, other: Self) -> bool:
        if len(self) != len(other):
            return False
        for key in self:
            if key not in other or self[key] != other[key]:
                return False
        return True

    @inner
    def __show__(self, out: inout[TextMaker]) -> None:
        out.add("ChainMap(")
        for at in range(len(self.maps)):
            if at > 0:
                out.add(", ")
            raw_show(self.maps[at], out)
        out.add(")")


@inner
def chained[K, V](maps: own[list[dict[K, V]]]) -> ChainMap[K, V]:
    made: ChainMap[K, V] = ChainMap()
    made.maps = maps
    return made


def ChainMap__1[K, V](one: own[dict[K, V]]) -> ChainMap[K, V]:
    return chained([one])


def ChainMap__2[K, V](one: own[dict[K, V]], two: own[dict[K, V]]) -> ChainMap[K, V]:
    return chained([one, two])


def ChainMap__3[K, V](one: own[dict[K, V]], two: own[dict[K, V]], three: own[dict[K, V]]) -> ChainMap[K, V]:
    return chained([one, two, three])
