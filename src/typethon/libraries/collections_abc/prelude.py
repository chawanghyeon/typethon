PRELUDE = """
class Iterable:
    @abstractmethod
    def __iter__(self) -> Iterator[T]: ...


class Iterator:
    @abstractmethod
    def __next__(self: inout[Self]) -> T: ...

    def __iter__(self) -> Self:
        return self


class Mapping:
    @abstractmethod
    def __getitem__(self, key: K) -> V: ...

    @abstractmethod
    def __iter__(self) -> Iterator[K]: ...

    @abstractmethod
    def __len__(self) -> int: ...

    def get(self, key: K, default: own[V | None] = None) -> V | None:
        try:
            return self[key]
        except KeyError:
            return default

    def get__default(self, key: K, default: own[V]) -> V:
        try:
            return self[key]
        except KeyError:
            return default

    def __contains__(self, key: K) -> bool:
        try:
            value = self[key]
        except KeyError:
            return False
        return True

    def keys(self) -> Iterator[K]:
        for key in self:
            yield key

    def values(self) -> Iterator[V]:
        for key in self:
            value = self[key]
            yield value

    def items(self) -> Iterator[tuple[K, V]]:
        for key in self:
            value = self[key]
            yield key, value

    def __eq__(self, other: Self) -> bool:
        mine = {key for key in self}
        if mine != {key for key in other}:
            return False
        for key in self:
            if self[key] != other[key]:
                return False
        return True


class MutableMapping(Mapping):
    @abstractmethod
    def __setitem__(self: inout[Self], key: K, value: own[V]) -> None: ...

    @abstractmethod
    def __delitem__(self: inout[Self], key: K) -> None: ...

    def pop(self: inout[Self], key: K) -> V:
        value = self[key]
        del self[key]
        return value

    def pop__default(self: inout[Self], key: K, default: own[V]) -> V:
        try:
            value = self[key]
        except KeyError:
            return default
        del self[key]
        return value

    def pop__none(self: inout[Self], key: K, default: own[V | None]) -> V | None:
        try:
            value = self[key]
        except KeyError:
            return default
        del self[key]
        return value

    def popitem(self: inout[Self]) -> tuple[K, V]:
        found: list[K] = []
        for key in self:
            found.append(key)
            break
        for first in found:
            value = self[first]
            del self[first]
            return first, value
        raise KeyError

    def clear(self: inout[Self]) -> None:
        try:
            while True:
                self.popitem()
        except KeyError:
            pass

    def update(self: inout[Self], items: Iterable[tuple[K, V]]) -> None:
        for key, value in items:
            self[key] = value

    def update__mapping(self: inout[Self], items: Mapping[K, V]) -> None:
        for key, value in items.items():
            self[key] = value

    def update__same(self: inout[Self], items: Self) -> None:
        for key in items:
            self[key] = items[key]

    def setdefault(self: inout[Self], key: K, default: own[V]) -> V:
        try:
            return self[key]
        except KeyError:
            self[key] = default
        return default


class Lent:
    def get(self, key: K, default: V | None = None) -> borrow[V | None]:
        try:
            return self[key]
        except KeyError:
            return default

    def get__default(self, key: K, default: V) -> borrow[V]:
        try:
            return self[key]
        except KeyError:
            return default

    def setdefault(self: inout[Self], key: K, default: own[V]) -> borrow[V]:
        if key not in self:
            self[key] = default
        return self[key]

    def pop(self: inout[Self], key: K) -> V:
        value = copy.deepcopy(self[key])
        del self[key]
        return value

    def pop__default(self: inout[Self], key: K, default: own[V]) -> V:
        if key not in self:
            return default
        return self.pop(key)

    def pop__none(self: inout[Self], key: K, default: own[V | None]) -> V | None:
        if key not in self:
            return default
        return self.pop(key)

    def popitem(self: inout[Self]) -> tuple[K, V]:
        found: list[K] = []
        for key in self:
            found.append(key)
            break
        for first in found:
            return first, self.pop(first)
        raise KeyError


class Listed:
    def keys(self) -> list[K]:
        return [key for key in self]

    def values(self) -> list[V]:
        return [self[key] for key in self]

    def items(self) -> list[tuple[K, V]]:
        return [(key, self[key]) for key in self]


class ListedMutableMapping:
    def update__python(self: inout[Self], items: Self | dict[K, V] | list[tuple[K, V]]) -> None:
        if isinstance(items, dict):
            for key, value in items.items():
                self[key] = value
        elif isinstance(items, list):
            for key, value in items:
                self[key] = value
        else:
            for key in items:
                self[key] = items[key]

    def pop__python(self: inout[Self], key: K, *default: V | None) -> V | None:
        if default and key not in self:
            return default[0]
        return self.pop(key)


class ListedMutableSequence:
    def extend__python(self: inout[Self], values: Self | list[T]) -> None:
        if isinstance(values, list):
            for item in values:
                self.append(item)
        else:
            for value in values:
                self.append(value)


class ListedSet:
    def isdisjoint__python(self, other: Self | list[T] | set[T]) -> bool:
        if isinstance(other, list):
            return self.isdisjoint(other)
        if isinstance(other, set):
            return self.isdisjoint(other)
        return self.isdisjoint(other)


class ListedMutableSet(ListedSet):
    pass


class Sequence:
    @abstractmethod
    def __getitem__(self, index: int) -> T: ...

    @abstractmethod
    def __len__(self) -> int: ...

    def __iter__(self) -> Iterator[T]:
        at = 0
        while True:
            try:
                item = self[at]
            except IndexError:
                return
            yield item
            at += 1

    def __reversed__(self) -> Iterator[T]:
        for at in range(len(self) - 1, -1, -1):
            item = self[at]
            yield item

    def __contains__(self, value: T) -> bool:
        for item in self:
            if item == value:
                return True
        return False

    def index(self, value: T, start: int = 0, stop: int | None = None) -> int:
        at = start if start >= 0 else max(len(self) + start, 0)
        last: int | None = stop
        if stop is not None and stop < 0:
            last = stop + len(self)
        while last is None or at < last:
            try:
                item = self[at]
            except IndexError:
                break
            if item == value:
                return at
            at += 1
        raise ValueError

    def count(self, value: T) -> int:
        total = 0
        for item in self:
            if item == value:
                total += 1
        return total


class MutableSequence(Sequence):
    @abstractmethod
    def __setitem__(self: inout[Self], index: int, value: own[T]) -> None: ...

    @abstractmethod
    def __delitem__(self: inout[Self], index: int) -> None: ...

    @abstractmethod
    def insert(self: inout[Self], index: int, value: own[T]) -> None: ...

    def append(self: inout[Self], value: own[T]) -> None:
        end = len(self)
        self.insert(end, value)

    def clear(self: inout[Self]) -> None:
        try:
            while True:
                self.pop()
        except IndexError:
            pass

    def reverse(self: inout[Self]) -> None:
        size = len(self)
        for i in range(size // 2):
            last = self[size - i - 1]
            first = self[i]
            self[i] = last
            self[size - i - 1] = first

    def extend(self: inout[Self], values: Iterable[T]) -> None:
        for value in values:
            self.append(value)

    def extend__same(self: inout[Self], values: Self) -> None:
        for value in values:
            self.append(value)

    def pop(self: inout[Self], index: int = -1) -> T:
        item = self[index]
        del self[index]
        return item

    def remove(self: inout[Self], value: T) -> None:
        at = self.index(value)
        del self[at]


class Set:
    @abstractmethod
    def __contains__(self, value: T) -> bool: ...

    @abstractmethod
    def __iter__(self) -> Iterator[T]: ...

    @abstractmethod
    def __len__(self) -> int: ...

    def __le__(self, other: Self) -> bool:
        if len(self) > len(other):
            return False
        for value in self:
            if value not in other:
                return False
        return True

    def __lt__(self, other: Self) -> bool:
        return len(self) < len(other) and self <= other

    def __ge__(self, other: Self) -> bool:
        if len(self) < len(other):
            return False
        for value in other:
            if value not in self:
                return False
        return True

    def __gt__(self, other: Self) -> bool:
        return len(self) > len(other) and self >= other

    def __eq__(self, other: Self) -> bool:
        return len(self) == len(other) and self <= other

    def __and__(self, other: Self) -> Self:
        return Made([value for value in other if value in self])

    def __or__(self, other: Self) -> Self:
        return Made([value for value in self] + [value for value in other])

    def __sub__(self, other: Self) -> Self:
        return Made([value for value in self if value not in other])

    def __xor__(self, other: Self) -> Self:
        return (self - other) | (other - self)

    def isdisjoint(self, other: Iterable[T]) -> bool:
        for value in other:
            if value in self:
                return False
        return True

    def isdisjoint__same(self, other: Self) -> bool:
        for value in other:
            if value in self:
                return False
        return True


class MutableSet(Set):
    @abstractmethod
    def add(self: inout[Self], value: T) -> None: ...

    @abstractmethod
    def discard(self: inout[Self], value: T) -> None: ...

    def remove(self: inout[Self], value: T) -> None:
        if value not in self:
            raise KeyError(value)
        self.discard(value)

    def pop(self: inout[Self]) -> T:
        found: list[T] = []
        for value in self:
            found.append(value)
            break
        for first in found:
            self.discard(first)
            return first
        raise KeyError

    def clear(self: inout[Self]) -> None:
        try:
            while True:
                self.pop()
        except KeyError:
            pass
"""
