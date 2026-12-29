from __future__ import annotations

from collections.abc import Collection, Iterable, Iterator, Mapping
from typing import Final, Generic, Self, TypeVar

from typethon import borrow, inout, own

K = TypeVar("K")
T = TypeVar("T")
V = TypeVar("V")
W = TypeVar("W")
X = TypeVar("X")
Y = TypeVar("Y")

PYTHON: Final = 311


class deque(Generic[T]):
    def __init__(self, *, maxlen: int | None = None) -> None:
        self.ttw__items: list[T] = []
        self.ttw__limit: int | None = maxlen
        if maxlen is not None and maxlen < 0:
            raise ValueError("maxlen must be non-negative")

    @property
    def maxlen(self) -> int | None:
        return self.ttw__limit

    def append(self: inout[Self], x: own[T], /) -> None:
        limit = self.ttw__limit
        if limit is not None and len(self.ttw__items) >= limit:
            if limit == 0:
                return
            self.ttw__items.pop(0)
        self.ttw__items.append(x)

    def appendleft(self: inout[Self], x: own[T], /) -> None:
        limit = self.ttw__limit
        if limit is not None and len(self.ttw__items) >= limit:
            if limit == 0:
                return
            self.ttw__items.pop()
        self.ttw__items.insert(0, x)

    def pop(self: inout[Self]) -> T:
        if len(self.ttw__items) == 0:
            raise IndexError("pop from an empty deque")
        return self.ttw__items.pop()

    def popleft(self: inout[Self]) -> T:
        if len(self.ttw__items) == 0:
            raise IndexError("pop from an empty deque")
        return self.ttw__items.pop(0)

    def extend(self: inout[Self], items: Iterable[T], /) -> None:
        for x in items:
            self.append(x)

    def extendleft(self: inout[Self], items: Iterable[T], /) -> None:
        for x in items:
            self.appendleft(x)

    def copy(self) -> Self:
        twin: deque[T] = deque(maxlen=self.ttw__limit)
        twin.ttw__items = self.ttw__items.copy()
        return twin

    def clear(self: inout[Self]) -> None:
        self.ttw__items.clear()

    def rotate(self: inout[Self], n: int = 1, /) -> None:
        size = len(self.ttw__items)
        if size == 0:
            return
        steps = n % size
        if steps * 2 <= size:
            for _ in range(steps):
                moved = self.ttw__items.pop()
                self.ttw__items.insert(0, moved)
        else:
            for _ in range(size - steps):
                moved = self.ttw__items.pop(0)
                self.ttw__items.append(moved)

    def reverse(self: inout[Self]) -> None:
        self.ttw__items.reverse()

    def count(self, x: T, /) -> int:
        return self.ttw__items.count(x)

    def index(self, x: T, /) -> int:
        for i in range(len(self.ttw__items)):
            if self.ttw__items[i] == x:
                return i
        raise ValueError("deque.index(x): x not in deque" if PYTHON >= 314 else f"{x!r} is not in deque")

    def insert(self: inout[Self], index: int, x: own[T], /) -> None:
        limit = self.ttw__limit
        if limit is not None and len(self.ttw__items) >= limit:
            raise IndexError("deque already at its maximum size")
        self.ttw__items.insert(index, x)

    def remove(self: inout[Self], x: T, /) -> None:
        for i in range(len(self.ttw__items)):
            if self.ttw__items[i] == x:
                del self.ttw__items[i]
                return
        raise ValueError("deque.remove(x): x not in deque")

    def __len__(self) -> int:
        return len(self.ttw__items)

    def __getitem__(self, index: int) -> borrow[T]:
        size = len(self.ttw__items)
        if index >= size or index < -size:
            raise IndexError("deque index out of range")
        return self.ttw__items[index]

    def __setitem__(self: inout[Self], index: int, value: own[T]) -> None:
        size = len(self.ttw__items)
        if index >= size or index < -size:
            raise IndexError("deque index out of range")
        self.ttw__items[index] = value

    def __delitem__(self: inout[Self], index: int) -> None:
        size = len(self.ttw__items)
        if index >= size or index < -size:
            raise IndexError("deque index out of range")
        del self.ttw__items[index]

    def __contains__(self, x: T) -> bool:
        return x in self.ttw__items

    def __iter__(self) -> Iterator[T]:
        for x in self.ttw__items:
            yield x

    def __eq__(self, other: Self) -> bool:
        return self.ttw__items == other.ttw__items

    def __repr__(self) -> str:
        limit = self.ttw__limit
        if limit is None:
            return f"deque({self.ttw__items})"
        return f"deque({self.ttw__items}, maxlen={limit})"


def deque__of(items: Collection[T], maxlen: int | None = None) -> deque[T]:
    held: deque[T] = deque(maxlen=maxlen)
    held.extend(items)
    return held


class Counter(Generic[T]):
    def __init__(self) -> None:
        self.ttw__counts: dict[T, int] = {}

    def update(self: inout[Self], items: Iterable[T]) -> None:
        for x in items:
            self.ttw__counts[x] = self.ttw__counts.get(x, 0) + 1

    def ttw__update__mapping(self: inout[Self], items: Mapping[T, int]) -> None:
        for key, count in items.items():
            self.ttw__counts[key] = self.ttw__counts.get(key, 0) + count

    def ttw__update__same(self: inout[Self], items: Self) -> None:
        for key, count in items.ttw__counts.items():
            self.ttw__counts[key] = self.ttw__counts.get(key, 0) + count

    def subtract(self: inout[Self], items: Iterable[T]) -> None:
        for x in items:
            self.ttw__counts[x] = self.ttw__counts.get(x, 0) - 1

    def ttw__subtract__mapping(self: inout[Self], items: Mapping[T, int]) -> None:
        for key, count in items.items():
            self.ttw__counts[key] = self.ttw__counts.get(key, 0) - count

    def ttw__subtract__same(self: inout[Self], items: Self) -> None:
        for key, count in items.ttw__counts.items():
            self.ttw__counts[key] = self.ttw__counts.get(key, 0) - count

    def total(self) -> int:
        n = 0
        for key in self.ttw__counts:
            n += self.ttw__counts[key]
        return n

    def most_common(self, n: int | None = None) -> list[tuple[T, int]]:
        pairs: list[tuple[T, int]] = []
        for key, count in self.ttw__counts.items():
            pairs.append((key, count))
        ranked = sorted(pairs, key=lambda pair: pair[1], reverse=True)
        if n is None:
            return ranked
        return ranked[: max(n, 0)]

    def elements(self) -> Iterator[T]:
        for key in self.ttw__counts:
            for _ in range(self.ttw__counts[key]):
                yield key

    def get(self, key: T, default: int | None = None) -> int | None:
        if key in self.ttw__counts:
            return self.ttw__counts[key]
        return default

    def pop(self: inout[Self], key: T) -> int:
        if key not in self.ttw__counts:
            raise KeyError(key)
        return self.ttw__counts.pop(key)

    def ttw__get_or(self, key: T, default: int) -> int:
        return self.ttw__counts[key] if key in self.ttw__counts else default

    def ttw__pop_or(self: inout[Self], key: T, default: int) -> int:
        return self.ttw__counts.pop(key) if key in self.ttw__counts else default

    def ttw__pop_given(self: inout[Self], key: T, default: int | None) -> int | None:
        return self.ttw__counts.pop(key) if key in self.ttw__counts else default

    def popitem(self: inout[Self]) -> tuple[T, int]:
        return self.ttw__counts.popitem()

    def setdefault(self: inout[Self], key: T, default: int) -> int:
        if key not in self.ttw__counts:
            self.ttw__counts[key] = default
        return self.ttw__counts[key]

    def copy(self) -> Self:
        twin: Counter[T] = Counter()
        twin.ttw__counts = self.ttw__counts.copy()
        return twin

    def clear(self: inout[Self]) -> None:
        self.ttw__counts.clear()

    def __len__(self) -> int:
        return len(self.ttw__counts)

    def __getitem__(self, key: T) -> int:
        return self.ttw__counts.get(key, 0)

    def __setitem__(self: inout[Self], key: T, value: int) -> None:
        self.ttw__counts[key] = value

    def __delitem__(self: inout[Self], key: T) -> None:
        if key in self.ttw__counts:
            del self.ttw__counts[key]

    def __contains__(self, key: T) -> bool:
        return key in self.ttw__counts

    def keys(self) -> Iterator[T]:
        for key in self.ttw__counts:
            yield key

    def values(self) -> Iterator[int]:
        for key in self.ttw__counts:
            yield self.ttw__counts[key]

    def items(self) -> Iterator[tuple[T, int]]:
        for key, count in self.ttw__counts.items():
            yield key, count

    def __iter__(self) -> Iterator[T]:
        for key in self.ttw__counts:
            yield key

    def __add__(self, other: Self) -> Self:
        result: Counter[T] = Counter()
        for key, count in self.ttw__counts.items():
            total = count + other.ttw__counts.get(key, 0)
            if total > 0:
                result.ttw__counts[key] = total
        for key, count in other.ttw__counts.items():
            if key not in self.ttw__counts and count > 0:
                result.ttw__counts[key] = count
        return result

    def __sub__(self, other: Self) -> Self:
        result: Counter[T] = Counter()
        for key, count in self.ttw__counts.items():
            left = count - other.ttw__counts.get(key, 0)
            if left > 0:
                result.ttw__counts[key] = left
        for key, count in other.ttw__counts.items():
            if key not in self.ttw__counts and count < 0:
                result.ttw__counts[key] = -count
        return result

    def __or__(self, other: Self) -> Self:
        result: Counter[T] = Counter()
        for key, count in self.ttw__counts.items():
            theirs = other.ttw__counts.get(key, 0)
            best = max(count, theirs)
            if best > 0:
                result.ttw__counts[key] = best
        for key, count in other.ttw__counts.items():
            if key not in self.ttw__counts and count > 0:
                result.ttw__counts[key] = count
        return result

    def __and__(self, other: Self) -> Self:
        result: Counter[T] = Counter()
        for key, count in self.ttw__counts.items():
            theirs = other.ttw__counts.get(key, 0)
            least = min(theirs, count)
            if least > 0:
                result.ttw__counts[key] = least
        return result

    def __pos__(self) -> Self:
        result: Counter[T] = Counter()
        for key, count in self.ttw__counts.items():
            if count > 0:
                result.ttw__counts[key] = count
        return result

    def __neg__(self) -> Self:
        result: Counter[T] = Counter()
        for key, count in self.ttw__counts.items():
            if count < 0:
                result.ttw__counts[key] = -count
        return result

    def __eq__(self, other: Self) -> bool:
        for key, count in self.ttw__counts.items():
            if count != other.ttw__counts.get(key, 0):
                return False
        for key, count in other.ttw__counts.items():
            if count != self.ttw__counts.get(key, 0):
                return False
        return True

    def __repr__(self) -> str:
        pairs = ", ".join(f"{key!r}: {count!r}" for key, count in self.most_common())
        return f"Counter({{{pairs}}})" if pairs else "Counter()"


def Counter__of(items: Iterable[T]) -> Counter[T]:
    held: Counter[T] = Counter()
    for x in items:
        held.ttw__counts[x] = held.ttw__counts.get(x, 0) + 1
    return held


def Counter__of__maybe(items: dict[T, int] | None) -> Counter[T]:
    held: Counter[T] = Counter()
    if items is not None:
        for key, count in items.items():
            held.ttw__counts[key] = count
    return held


def Counter__of__same(items: Counter[T]) -> Counter[T]:
    held: Counter[T] = Counter()
    for key, count in items.ttw__counts.items():
        held.ttw__counts[key] = count
    return held


def Counter__of__mapping(items: Mapping[T, int]) -> Counter[T]:
    held: Counter[T] = Counter()
    for key, count in items.items():
        held.ttw__counts[key] = held.ttw__counts.get(key, 0) + count
    return held


class OrderedDict(Generic[K, V]):
    def __init__(self) -> None:
        self.ttw__data: dict[K, V] = {}

    def __len__(self) -> int:
        return len(self.ttw__data)

    def __getitem__(self, key: K) -> borrow[V]:
        if key not in self.ttw__data:
            raise KeyError(key)
        return self.ttw__data[key]

    def __setitem__(self: inout[Self], key: K, value: own[V]) -> None:
        self.ttw__data[key] = value

    def __delitem__(self: inout[Self], key: K) -> None:
        if key not in self.ttw__data:
            raise KeyError(key)
        del self.ttw__data[key]

    def __contains__(self, key: K) -> bool:
        return key in self.ttw__data

    def __iter__(self) -> Iterator[K]:
        for key in self.ttw__data:
            yield key

    def keys(self) -> Iterator[K]:
        for key in self.ttw__data:
            yield key

    def values(self) -> Iterator[V]:
        for key in self.ttw__data:
            yield self.ttw__data[key]

    def items(self) -> Iterator[tuple[K, V]]:
        for key, value in self.ttw__data.items():
            yield key, value

    def get(self, key: K, default: V | None = None) -> borrow[V | None]:
        if key in self.ttw__data:
            return self.ttw__data[key]
        return default

    def pop(self: inout[Self], key: K) -> V:
        if key not in self.ttw__data:
            raise KeyError(key)
        return self.ttw__data.pop(key)

    def popitem(self: inout[Self], last: bool = True) -> tuple[K, V]:
        if len(self.ttw__data) == 0:
            raise KeyError("dictionary is empty")
        if last:
            return self.ttw__data.popitem()
        keys = list(self.ttw__data)
        first = keys[0]
        return first, self.ttw__data.pop(first)

    def move_to_end(self: inout[Self], key: K, last: bool = True) -> None:
        if key not in self.ttw__data:
            raise KeyError(key)
        if last:
            moved = self.ttw__data.pop(key)
            self.ttw__data[key] = moved
            return
        fresh: dict[K, V] = {}
        fresh[key] = self.ttw__data.pop(key)
        for other in list(self.ttw__data):
            fresh[other] = self.ttw__data.pop(other)
        self.ttw__data = fresh

    def setdefault(self: inout[Self], key: K, default: own[V]) -> borrow[V]:
        if key not in self.ttw__data:
            self.ttw__data[key] = default
        return self.ttw__data[key]

    def ttw__get_or(self, key: K, default: V) -> borrow[V]:
        if key in self.ttw__data:
            return self.ttw__data[key]
        return default

    def ttw__pop_or(self: inout[Self], key: K, default: own[V]) -> V:
        if key in self.ttw__data:
            return self.ttw__data.pop(key)
        return default

    def ttw__pop_given(self: inout[Self], key: K, default: own[V | None]) -> V | None:
        if key in self.ttw__data:
            return self.ttw__data.pop(key)
        return default

    def update(self: inout[Self], items: Iterable[tuple[K, V]]) -> None:
        for key, value in items:
            self.ttw__data[key] = value

    def ttw__update__mapping(self: inout[Self], items: Mapping[K, V]) -> None:
        for key, value in items.items():
            self.ttw__data[key] = value

    def ttw__update__same(self: inout[Self], items: Self) -> None:
        for key, value in items.ttw__data.items():
            self.ttw__data[key] = value

    def copy(self) -> Self:
        twin: OrderedDict[K, V] = OrderedDict()
        twin.ttw__data = self.ttw__data.copy()
        return twin

    def clear(self: inout[Self]) -> None:
        self.ttw__data.clear()

    def __eq__(self, other: Self) -> bool:
        if len(self.ttw__data) != len(other.ttw__data):
            return False
        mine = list(self.ttw__data)
        theirs = list(other.ttw__data)
        for i in range(len(mine)):
            if mine[i] != theirs[i] or self.ttw__data[mine[i]] != other.ttw__data[theirs[i]]:
                return False
        return True

    def __repr__(self) -> str:
        if len(self.ttw__data) == 0:
            return "OrderedDict()"
        pairs = ", ".join(f"({key!r}, {self.ttw__data[key]!r})" for key in self.ttw__data)
        shown = [f"OrderedDict([{pairs}])", f"OrderedDict({self.ttw__data})"]
        return shown[1 if PYTHON >= 312 else 0]


def OrderedDict__of(items: Iterable[tuple[K, V]]) -> OrderedDict[K, V]:
    held: OrderedDict[K, V] = OrderedDict()
    for key, value in items:
        held.ttw__data[key] = value
    return held


class ChainMap(Generic[K, V]):
    def __init__(self) -> None:
        self.maps: list[dict[K, V]] = [{}]

    def __len__(self) -> int:
        return len(self.ttw__order())

    def ttw__order(self) -> list[K]:
        seen: dict[K, bool] = {}
        for i in range(len(self.maps) - 1, -1, -1):
            for key in self.maps[i]:
                seen[key] = True
        return [key for key in seen]

    def ttw__holding(self, key: K) -> int:
        for i in range(len(self.maps)):
            if key in self.maps[i]:
                return i
        raise KeyError(key)

    def __getitem__(self, key: K) -> borrow[V]:
        return self.maps[self.ttw__holding(key)][key]

    def __setitem__(self: inout[Self], key: K, value: own[V]) -> None:
        self.maps[0][key] = value

    def __delitem__(self: inout[Self], key: K) -> None:
        if key not in self.maps[0]:
            raise KeyError(f"Key not found in the first mapping: {key!r}")
        del self.maps[0][key]

    def __contains__(self, key: K) -> bool:
        for i in range(len(self.maps)):
            if key in self.maps[i]:
                return True
        return False

    def __iter__(self) -> Iterator[K]:
        for key in self.ttw__order():
            yield key

    def keys(self) -> Iterator[K]:
        for key in self.ttw__order():
            yield key

    def values(self) -> Iterator[V]:
        for key in self.ttw__order():
            yield self.maps[self.ttw__holding(key)][key]

    def items(self) -> Iterator[tuple[K, V]]:
        for key in self.ttw__order():
            yield key, self.maps[self.ttw__holding(key)][key]

    def get(self, key: K, default: V | None = None) -> borrow[V | None]:
        if key in self:
            return self[key]
        return default

    def pop(self: inout[Self], key: K) -> V:
        if key not in self.maps[0]:
            raise KeyError(f"Key not found in the first mapping: {key!r}")
        return self.maps[0].pop(key)

    def popitem(self: inout[Self]) -> tuple[K, V]:
        if len(self.maps[0]) == 0:
            raise KeyError("No keys found in the first mapping.")
        return self.maps[0].popitem()

    def setdefault(self: inout[Self], key: K, default: own[V]) -> borrow[V]:
        for i in range(len(self.maps)):
            if key in self.maps[i]:
                return self.maps[i][key]
        self.maps[0][key] = default
        return self.maps[0][key]

    def ttw__get_or(self, key: K, default: V) -> borrow[V]:
        if key in self:
            return self[key]
        return default

    def ttw__pop_or(self: inout[Self], key: K, default: own[V]) -> V:
        if key in self.maps[0]:
            return self.maps[0].pop(key)
        return default

    def ttw__pop_given(self: inout[Self], key: K, default: own[V | None]) -> V | None:
        if key in self.maps[0]:
            return self.maps[0].pop(key)
        return default

    def clear(self: inout[Self]) -> None:
        self.maps[0].clear()

    def new_child(self: own[Self], m: own[dict[K, V] | None] = None) -> Self:
        if m is None:
            self.maps.insert(0, {})
        else:
            self.maps.insert(0, m)
        return self

    @property
    def parents(self: own[Self]) -> Self:
        if len(self.maps) < 2:
            self.maps = [{}]
        else:
            self.maps.pop(0)
        return self

    def __eq__(self, other: Self) -> bool:
        if len(self) != len(other):
            return False
        for key in self.ttw__order():
            if key not in other or self[key] != other[key]:
                return False
        return True

    def __repr__(self) -> str:
        return "ChainMap(" + ", ".join(f"{found!r}" for found in self.maps) + ")"


def ChainMap__of(maps: own[list[dict[K, V]]]) -> ChainMap[K, V]:
    held: ChainMap[K, V] = ChainMap()
    if len(maps) > 0:
        held.maps = maps
    return held


FACTORY: Final = ""


def made() -> V:
    raise NotImplementedError


class defaultdict(Generic[K, V]):
    def __init__(self) -> None:
        self.ttw__data: dict[K, V] = {}

    def __len__(self) -> int:
        return len(self.ttw__data)

    def __getitem__(self: inout[Self], key: K) -> borrow[V]:
        if key not in self.ttw__data:
            fresh: V = made()
            self.ttw__data[key] = fresh
        return self.ttw__data[key]

    def __setitem__(self: inout[Self], key: K, value: own[V]) -> None:
        self.ttw__data[key] = value

    def __delitem__(self: inout[Self], key: K) -> None:
        if key not in self.ttw__data:
            raise KeyError(key)
        del self.ttw__data[key]

    def __contains__(self, key: K) -> bool:
        return key in self.ttw__data

    def __iter__(self) -> Iterator[K]:
        for key in self.ttw__data:
            yield key

    def keys(self) -> Iterator[K]:
        for key in self.ttw__data:
            yield key

    def values(self) -> Iterator[V]:
        for key in self.ttw__data:
            yield self.ttw__data[key]

    def items(self) -> Iterator[tuple[K, V]]:
        for key, value in self.ttw__data.items():
            yield key, value

    def get(self, key: K, default: V | None = None) -> borrow[V | None]:
        if key in self.ttw__data:
            return self.ttw__data[key]
        return default

    def pop(self: inout[Self], key: K) -> V:
        if key not in self.ttw__data:
            raise KeyError(key)
        return self.ttw__data.pop(key)

    def setdefault(self: inout[Self], key: K, default: own[V]) -> borrow[V]:
        if key not in self.ttw__data:
            self.ttw__data[key] = default
        return self.ttw__data[key]

    def ttw__get_or(self, key: K, default: V) -> borrow[V]:
        if key in self.ttw__data:
            return self.ttw__data[key]
        return default

    def ttw__pop_or(self: inout[Self], key: K, default: own[V]) -> V:
        if key in self.ttw__data:
            return self.ttw__data.pop(key)
        return default

    def ttw__pop_given(self: inout[Self], key: K, default: own[V | None]) -> V | None:
        if key in self.ttw__data:
            return self.ttw__data.pop(key)
        return default

    def update(self: inout[Self], items: Iterable[tuple[K, V]]) -> None:
        for key, value in items:
            self.ttw__data[key] = value

    def ttw__update__mapping(self: inout[Self], items: Mapping[K, V]) -> None:
        for key, value in items.items():
            self.ttw__data[key] = value

    def ttw__update__same(self: inout[Self], items: Self) -> None:
        for key, value in items.ttw__data.items():
            self.ttw__data[key] = value

    def popitem(self: inout[Self]) -> tuple[K, V]:
        return self.ttw__data.popitem()

    def __eq__(self, other: Self) -> bool:
        return self.ttw__data == other.ttw__data

    def copy(self) -> Self:
        twin: Self = defaultdict()
        twin.ttw__data = self.ttw__data.copy()
        return twin

    def clear(self: inout[Self]) -> None:
        self.ttw__data.clear()

    def __repr__(self) -> str:
        return f"defaultdict({FACTORY}, {self.ttw__data})"


__all__ = ["ChainMap", "Counter", "OrderedDict", "OrderedDict__of", "deque", "deque__of"]
