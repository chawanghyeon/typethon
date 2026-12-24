from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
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
        self.items: list[T] = []
        self.limit: int | None = maxlen
        if maxlen is not None and maxlen < 0:
            raise ValueError("maxlen must be non-negative")

    @property
    def maxlen(self) -> int | None:
        return self.limit

    def append(self: inout[Self], x: own[T]) -> None:
        limit = self.limit
        if limit is not None and len(self.items) >= limit:
            if limit == 0:
                return
            self.items.pop(0)
        self.items.append(x)

    def appendleft(self: inout[Self], x: own[T]) -> None:
        limit = self.limit
        if limit is not None and len(self.items) >= limit:
            if limit == 0:
                return
            self.items.pop()
        self.items.insert(0, x)

    def pop(self: inout[Self]) -> T:
        if len(self.items) == 0:
            raise IndexError("pop from an empty deque")
        return self.items.pop()

    def popleft(self: inout[Self]) -> T:
        if len(self.items) == 0:
            raise IndexError("pop from an empty deque")
        return self.items.pop(0)

    def extend(self: inout[Self], items: Iterable[T]) -> None:
        for x in items:
            self.append(x)

    def extendleft(self: inout[Self], items: Iterable[T]) -> None:
        for x in items:
            self.appendleft(x)

    def clear(self: inout[Self]) -> None:
        self.items.clear()

    def rotate(self: inout[Self], n: int = 1) -> None:
        size = len(self.items)
        if size == 0:
            return
        steps = n % size
        if steps * 2 <= size:
            for _ in range(steps):
                moved = self.items.pop()
                self.items.insert(0, moved)
        else:
            for _ in range(size - steps):
                moved = self.items.pop(0)
                self.items.append(moved)

    def reverse(self: inout[Self]) -> None:
        self.items.reverse()

    def count(self, x: T) -> int:
        return self.items.count(x)

    def index(self, x: T) -> int:
        for i in range(len(self.items)):
            if self.items[i] == x:
                return i
        raise ValueError("deque.index(x): x not in deque" if PYTHON >= 314 else f"{x!r} is not in deque")

    def insert(self: inout[Self], index: int, x: own[T]) -> None:
        limit = self.limit
        if limit is not None and len(self.items) >= limit:
            raise IndexError("deque already at its maximum size")
        self.items.insert(index, x)

    def remove(self: inout[Self], x: T) -> None:
        if x not in self.items:
            raise ValueError("deque.remove(x): x not in deque")
        self.items.remove(x)

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, index: int) -> borrow[T]:
        size = len(self.items)
        if index >= size or index < -size:
            raise IndexError("deque index out of range")
        return self.items[index]

    def __setitem__(self: inout[Self], index: int, value: own[T]) -> None:
        size = len(self.items)
        if index >= size or index < -size:
            raise IndexError("deque index out of range")
        self.items[index] = value

    def __delitem__(self: inout[Self], index: int) -> None:
        size = len(self.items)
        if index >= size or index < -size:
            raise IndexError("deque index out of range")
        del self.items[index]

    def __contains__(self, x: T) -> bool:
        return x in self.items

    def __iter__(self) -> Iterator[T]:
        for x in self.items:
            yield x

    def __eq__(self, other: Self) -> bool:
        return self.items == other.items

    def __repr__(self) -> str:
        limit = self.limit
        if limit is None:
            return f"deque({self.items})"
        return f"deque({self.items}, maxlen={limit})"


def deque__of(items: list[T], maxlen: int | None = None) -> deque[T]:
    held: deque[T] = deque(maxlen=maxlen)
    held.extend(items)
    return held


class Counter(Generic[T]):
    def __init__(self) -> None:
        self.counts: dict[T, int] = {}

    def update(self: inout[Self], items: Iterable[T]) -> None:
        for x in items:
            self.counts[x] = self.counts.get(x, 0) + 1

    def update__mapping(self: inout[Self], items: Mapping[T, int]) -> None:
        for key, count in items.items():
            self.counts[key] = self.counts.get(key, 0) + count

    def update__same(self: inout[Self], items: Self) -> None:
        for key, count in items.counts.items():
            self.counts[key] = self.counts.get(key, 0) + count

    def subtract(self: inout[Self], items: Iterable[T]) -> None:
        for x in items:
            self.counts[x] = self.counts.get(x, 0) - 1

    def subtract__mapping(self: inout[Self], items: Mapping[T, int]) -> None:
        for key, count in items.items():
            self.counts[key] = self.counts.get(key, 0) - count

    def subtract__same(self: inout[Self], items: Self) -> None:
        for key, count in items.counts.items():
            self.counts[key] = self.counts.get(key, 0) - count

    def total(self) -> int:
        n = 0
        for key in self.counts:
            n += self.counts[key]
        return n

    def most_common(self, n: int | None = None) -> list[tuple[T, int]]:
        pairs: list[tuple[T, int]] = []
        for key, count in self.counts.items():
            pairs.append((key, count))
        ranked = sorted(pairs, key=lambda pair: pair[1], reverse=True)
        if n is None:
            return ranked
        return ranked[: max(n, 0)]

    def elements(self) -> Iterator[T]:
        for key in self.counts:
            for _ in range(self.counts[key]):
                yield key

    def get(self, key: T, default: int | None = None) -> int | None:
        if key in self.counts:
            return self.counts[key]
        return default

    def pop(self: inout[Self], key: T) -> int:
        if key not in self.counts:
            raise KeyError(key)
        return self.counts.pop(key)

    def get_or(self, key: T, default: int) -> int:
        return self.counts[key] if key in self.counts else default

    def pop_or(self: inout[Self], key: T, default: int) -> int:
        return self.counts.pop(key) if key in self.counts else default

    def pop_given(self: inout[Self], key: T, default: int | None) -> int | None:
        return self.counts.pop(key) if key in self.counts else default

    def popitem(self: inout[Self]) -> tuple[T, int]:
        if len(self.counts) == 0:
            raise KeyError("dictionary is empty")
        return self.counts.popitem()

    def setdefault(self: inout[Self], key: T, default: int) -> int:
        if key not in self.counts:
            self.counts[key] = default
        return self.counts[key]

    def copy(self) -> Self:
        twin: Counter[T] = Counter()
        twin.counts = self.counts.copy()
        return twin

    def clear(self: inout[Self]) -> None:
        self.counts.clear()

    def __len__(self) -> int:
        return len(self.counts)

    def __getitem__(self, key: T) -> int:
        return self.counts.get(key, 0)

    def __setitem__(self: inout[Self], key: T, value: int) -> None:
        self.counts[key] = value

    def __delitem__(self: inout[Self], key: T) -> None:
        if key in self.counts:
            del self.counts[key]

    def __contains__(self, key: T) -> bool:
        return key in self.counts

    def keys(self) -> Iterator[T]:
        for key in self.counts:
            yield key

    def values(self) -> Iterator[int]:
        for key in self.counts:
            yield self.counts[key]

    def items(self) -> Iterator[tuple[T, int]]:
        for key, count in self.counts.items():
            yield key, count

    def __iter__(self) -> Iterator[T]:
        for key in self.counts:
            yield key

    def __add__(self, other: Self) -> Self:
        result: Counter[T] = Counter()
        for key, count in self.counts.items():
            total = count + other.counts.get(key, 0)
            if total > 0:
                result.counts[key] = total
        for key, count in other.counts.items():
            if key not in self.counts and count > 0:
                result.counts[key] = count
        return result

    def __sub__(self, other: Self) -> Self:
        result: Counter[T] = Counter()
        for key, count in self.counts.items():
            left = count - other.counts.get(key, 0)
            if left > 0:
                result.counts[key] = left
        for key, count in other.counts.items():
            if key not in self.counts and count < 0:
                result.counts[key] = -count
        return result

    def __or__(self, other: Self) -> Self:
        result: Counter[T] = Counter()
        for key, count in self.counts.items():
            theirs = other.counts.get(key, 0)
            best = max(count, theirs)
            if best > 0:
                result.counts[key] = best
        for key, count in other.counts.items():
            if key not in self.counts and count > 0:
                result.counts[key] = count
        return result

    def __and__(self, other: Self) -> Self:
        result: Counter[T] = Counter()
        for key, count in self.counts.items():
            theirs = other.counts.get(key, 0)
            least = min(theirs, count)
            if least > 0:
                result.counts[key] = least
        return result

    def __pos__(self) -> Self:
        result: Counter[T] = Counter()
        for key, count in self.counts.items():
            if count > 0:
                result.counts[key] = count
        return result

    def __neg__(self) -> Self:
        result: Counter[T] = Counter()
        for key, count in self.counts.items():
            if count < 0:
                result.counts[key] = -count
        return result

    def __eq__(self, other: Self) -> bool:
        for key, count in self.counts.items():
            if count != other.counts.get(key, 0):
                return False
        for key, count in other.counts.items():
            if count != self.counts.get(key, 0):
                return False
        return True

    def __repr__(self) -> str:
        pairs = ", ".join(f"{key!r}: {count!r}" for key, count in self.most_common())
        return f"Counter({{{pairs}}})" if pairs else "Counter()"


def Counter__of(items: Iterable[T]) -> Counter[T]:
    held: Counter[T] = Counter()
    for x in items:
        held.counts[x] = held.counts.get(x, 0) + 1
    return held


def Counter__of__maybe(items: dict[T, int] | None) -> Counter[T]:
    held: Counter[T] = Counter()
    if items is not None:
        for key, count in items.items():
            held.counts[key] = count
    return held


def Counter__of__same(items: Counter[T]) -> Counter[T]:
    held: Counter[T] = Counter()
    for key, count in items.counts.items():
        held.counts[key] = count
    return held


def Counter__of__mapping(items: Mapping[T, int]) -> Counter[T]:
    held: Counter[T] = Counter()
    for key, count in items.items():
        held.counts[key] = held.counts.get(key, 0) + count
    return held


class OrderedDict(Generic[K, V]):
    def __init__(self) -> None:
        self.data: dict[K, V] = {}

    def __len__(self) -> int:
        return len(self.data)

    def __getitem__(self, key: K) -> borrow[V]:
        if key not in self.data:
            raise KeyError(key)
        return self.data[key]

    def __setitem__(self: inout[Self], key: K, value: own[V]) -> None:
        self.data[key] = value

    def __delitem__(self: inout[Self], key: K) -> None:
        if key not in self.data:
            raise KeyError(key)
        del self.data[key]

    def __contains__(self, key: K) -> bool:
        return key in self.data

    def __iter__(self) -> Iterator[K]:
        for key in self.data:
            yield key

    def keys(self) -> Iterator[K]:
        for key in self.data:
            yield key

    def values(self) -> Iterator[V]:
        for key in self.data:
            yield self.data[key]

    def items(self) -> Iterator[tuple[K, V]]:
        for key, value in self.data.items():
            yield key, value

    def get(self, key: K, default: V | None = None) -> borrow[V | None]:
        if key in self.data:
            return self.data[key]
        return default

    def pop(self: inout[Self], key: K) -> V:
        if key not in self.data:
            raise KeyError(key)
        return self.data.pop(key)

    def popitem(self: inout[Self], last: bool = True) -> tuple[K, V]:
        if len(self.data) == 0:
            raise KeyError("dictionary is empty")
        if last:
            return self.data.popitem()
        keys = list(self.data)
        first = keys[0]
        return first, self.data.pop(first)

    def move_to_end(self: inout[Self], key: K, last: bool = True) -> None:
        if key not in self.data:
            raise KeyError(key)
        if last:
            moved = self.data.pop(key)
            self.data[key] = moved
            return
        fresh: dict[K, V] = {}
        fresh[key] = self.data.pop(key)
        for other in list(self.data):
            fresh[other] = self.data.pop(other)
        self.data = fresh

    def setdefault(self: inout[Self], key: K, default: own[V]) -> borrow[V]:
        if key not in self.data:
            self.data[key] = default
        return self.data[key]

    def get_or(self, key: K, default: V) -> borrow[V]:
        if key in self.data:
            return self.data[key]
        return default

    def pop_or(self: inout[Self], key: K, default: own[V]) -> V:
        if key in self.data:
            return self.data.pop(key)
        return default

    def pop_given(self: inout[Self], key: K, default: own[V | None]) -> V | None:
        if key in self.data:
            return self.data.pop(key)
        return default

    def update(self: inout[Self], items: Iterable[tuple[K, V]]) -> None:
        for key, value in items:
            self.data[key] = value

    def update__mapping(self: inout[Self], items: Mapping[K, V]) -> None:
        for key, value in items.items():
            self.data[key] = value

    def update__same(self: inout[Self], items: Self) -> None:
        for key, value in items.data.items():
            self.data[key] = value

    def copy(self) -> Self:
        twin: OrderedDict[K, V] = OrderedDict()
        twin.data = self.data.copy()
        return twin

    def clear(self: inout[Self]) -> None:
        self.data.clear()

    def __eq__(self, other: Self) -> bool:
        if len(self.data) != len(other.data):
            return False
        mine = list(self.data)
        theirs = list(other.data)
        for i in range(len(mine)):
            if mine[i] != theirs[i] or self.data[mine[i]] != other.data[theirs[i]]:
                return False
        return True

    def __repr__(self) -> str:
        if len(self.data) == 0:
            return "OrderedDict()"
        pairs = ", ".join(f"({key!r}, {self.data[key]!r})" for key in self.data)
        shown = [f"OrderedDict([{pairs}])", f"OrderedDict({self.data})"]
        return shown[1 if PYTHON >= 312 else 0]


def OrderedDict__of(items: list[tuple[K, V]]) -> OrderedDict[K, V]:
    held: OrderedDict[K, V] = OrderedDict()
    for key, value in items:
        held.data[key] = value
    return held


class ChainMap(Generic[K, V]):
    def __init__(self) -> None:
        self.maps: list[dict[K, V]] = [{}]

    def __len__(self) -> int:
        return len(self.order())

    def order(self) -> list[K]:
        seen: dict[K, bool] = {}
        for i in range(len(self.maps) - 1, -1, -1):
            for key in self.maps[i]:
                seen[key] = True
        return [key for key in seen]

    def holding(self, key: K) -> int:
        for i in range(len(self.maps)):
            if key in self.maps[i]:
                return i
        raise KeyError(key)

    def __getitem__(self, key: K) -> borrow[V]:
        return self.maps[self.holding(key)][key]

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
        for key in self.order():
            yield key

    def keys(self) -> Iterator[K]:
        for key in self.order():
            yield key

    def values(self) -> Iterator[V]:
        for key in self.order():
            yield self.maps[self.holding(key)][key]

    def items(self) -> Iterator[tuple[K, V]]:
        for key in self.order():
            yield key, self.maps[self.holding(key)][key]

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

    def get_or(self, key: K, default: V) -> borrow[V]:
        if key in self:
            return self[key]
        return default

    def pop_or(self: inout[Self], key: K, default: own[V]) -> V:
        if key in self.maps[0]:
            return self.maps[0].pop(key)
        return default

    def pop_given(self: inout[Self], key: K, default: own[V | None]) -> V | None:
        if key in self.maps[0]:
            return self.maps[0].pop(key)
        return default

    def clear(self: inout[Self]) -> None:
        self.maps[0].clear()

    def new_child(self: own[Self]) -> Self:
        self.maps.insert(0, {})
        return self

    @property
    def parents(self) -> Self:
        rest: ChainMap[K, V] = ChainMap()
        rest.maps = []
        for i in range(1, len(self.maps)):
            copied: dict[K, V] = {key: value for key, value in self.maps[i].items()}
            rest.maps.append(copied)
        if len(rest.maps) == 0:
            rest.maps.append({})
        return rest

    def __eq__(self, other: Self) -> bool:
        if len(self) != len(other):
            return False
        for key in self.order():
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
        self.data: dict[K, V] = {}

    def __len__(self) -> int:
        return len(self.data)

    def __getitem__(self: inout[Self], key: K) -> borrow[V]:
        if key not in self.data:
            fresh: V = made()
            self.data[key] = fresh
        return self.data[key]

    def __setitem__(self: inout[Self], key: K, value: own[V]) -> None:
        self.data[key] = value

    def __delitem__(self: inout[Self], key: K) -> None:
        if key not in self.data:
            raise KeyError(key)
        del self.data[key]

    def __contains__(self, key: K) -> bool:
        return key in self.data

    def __iter__(self) -> Iterator[K]:
        for key in self.data:
            yield key

    def keys(self) -> Iterator[K]:
        for key in self.data:
            yield key

    def values(self) -> Iterator[V]:
        for key in self.data:
            yield self.data[key]

    def items(self) -> Iterator[tuple[K, V]]:
        for key, value in self.data.items():
            yield key, value

    def get(self, key: K, default: V | None = None) -> borrow[V | None]:
        if key in self.data:
            return self.data[key]
        return default

    def pop(self: inout[Self], key: K) -> V:
        if key not in self.data:
            raise KeyError(key)
        return self.data.pop(key)

    def setdefault(self: inout[Self], key: K, default: own[V]) -> borrow[V]:
        if key not in self.data:
            self.data[key] = default
        return self.data[key]

    def get_or(self, key: K, default: V) -> borrow[V]:
        if key in self.data:
            return self.data[key]
        return default

    def pop_or(self: inout[Self], key: K, default: own[V]) -> V:
        if key in self.data:
            return self.data.pop(key)
        return default

    def pop_given(self: inout[Self], key: K, default: own[V | None]) -> V | None:
        if key in self.data:
            return self.data.pop(key)
        return default

    def update(self: inout[Self], items: Iterable[tuple[K, V]]) -> None:
        for key, value in items:
            self.data[key] = value

    def update__mapping(self: inout[Self], items: Mapping[K, V]) -> None:
        for key, value in items.items():
            self.data[key] = value

    def update__same(self: inout[Self], items: Self) -> None:
        for key, value in items.data.items():
            self.data[key] = value

    def popitem(self: inout[Self]) -> tuple[K, V]:
        if len(self.data) == 0:
            raise KeyError("dictionary is empty")
        return self.data.popitem()

    def __eq__(self, other: Self) -> bool:
        return self.data == other.data

    def clear(self: inout[Self]) -> None:
        self.data.clear()

    def __repr__(self) -> str:
        return f"defaultdict({FACTORY}, {self.data})"


__all__ = ["ChainMap", "Counter", "OrderedDict", "OrderedDict__of", "deque", "deque__of"]
