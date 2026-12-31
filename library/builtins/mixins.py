from collections.abc import Iterator
from typing import Self

from typethon import borrow, inout, own


class IteratorParts[T]:
    def __next__(self: inout[Self]) -> T:
        raise NotImplementedError

    def __iter__(self) -> Self:
        return self


class MappingParts[K, V]:
    def __getitem__(self, key: K) -> V:
        raise NotImplementedError

    def __len__(self) -> int:
        raise NotImplementedError

    def __iter__(self) -> Iterator[K]:
        raise NotImplementedError

    def get__1(self, key: K) -> V | None:
        try:
            return self[key]
        except KeyError:
            return None

    def get__2(self, key: K, default: own[V]) -> V:
        try:
            return self[key]
        except KeyError:
            return default

    def __contains__(self, key: K) -> bool:
        try:
            self[key]
        except KeyError:
            return False
        return True

    @inner
    def as_table(self) -> dict[K, V]:
        made: dict[K, V] = {}
        for key in self:
            made[key] = self[key]
        return made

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


class MutableMappingParts[K, V](MappingParts[K, V]):
    def __setitem__(self: inout[Self], key: K, value: own[V]) -> None:
        raise NotImplementedError

    def __delitem__(self: inout[Self], key: K) -> None:
        raise NotImplementedError

    def pop__1(self: inout[Self], key: K) -> V:
        value = self[key]
        del self[key]
        return value

    def pop__2(self: inout[Self], key: K, default: own[V]) -> V:
        try:
            value = self[key]
        except KeyError:
            return default
        del self[key]
        return value

    def pop__none(self: inout[Self], key: K) -> V | None:
        try:
            value = self[key]
        except KeyError:
            return None
        del self[key]
        return value

    def popitem(self: inout[Self]) -> tuple[K, V]:
        found = [key for key in self]
        if not found:
            raise KeyError
        first = found[0]
        value = self[first]
        del self[first]
        return first, value

    def clear(self: inout[Self]) -> None:
        try:
            while True:
                self.popitem()
        except KeyError:
            pass

    def setdefault(self: inout[Self], key: K, default: own[V]) -> V:
        try:
            return self[key]
        except KeyError:
            self[key] = default
        return default


    @inner
    def update_table(self: inout[Self], items: dict[K, V]) -> None:
        for key, value in items.items():
            self[key] = value

    @inner
    def update_same(self: inout[Self], items: Self) -> None:
        for key in items:
            self[key] = items[key]

    @inner
    def update_rows(self: inout[Self], items: list[tuple[K, V]]) -> None:
        for key, value in items:
            self[key] = value


class MappingLent[K, V](MappingParts[K, V]):
    @shares
    def get__1(self, key: K) -> Lent[V] | None:
        try:
            return self[key]
        except KeyError:
            pass
        return None

    @shares
    def get__2(self, key: K, default: V) -> Lent[V]:
        try:
            return self[key]
        except KeyError:
            pass
        return default


class MutableMappingLent[K, V](MutableMappingParts[K, V]):
    @shares
    def get__1(self, key: K) -> Lent[V] | None:
        try:
            return self[key]
        except KeyError:
            pass
        return None

    @shares
    def get__2(self, key: K, default: V) -> Lent[V]:
        try:
            return self[key]
        except KeyError:
            pass
        return default

    def setdefault(self: inout[Self], key: K, default: own[V]) -> borrow[V]:
        if key not in self:
            self[key] = default
        return self[key]

    def pop__1(self: inout[Self], key: K) -> V:
        value = raw_copy(self[key])
        del self[key]
        return value

    def pop__2(self: inout[Self], key: K, default: own[V]) -> V:
        if key not in self:
            return default
        return self.pop(key)

    def pop__none(self: inout[Self], key: K) -> V | None:
        if key not in self:
            return None
        return self.pop(key)

    def popitem(self: inout[Self]) -> tuple[K, V]:
        for key in self:
            first = key
            break
        else:
            raise KeyError
        return first, self.pop(first)


class SequenceParts[T]:
    def __getitem__(self, index: int) -> T:
        raise NotImplementedError

    def __len__(self) -> int:
        raise NotImplementedError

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
        last = stop
        if last is not None and last < 0:
            last += len(self)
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


class MutableSequenceParts[T](SequenceParts[T]):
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
        for at in range(size // 2):
            last = self[size - at - 1]
            first = self[at]
            self[at] = last
            self[size - at - 1] = first

    def extend(self: inout[Self], values: list[T]) -> None:
        for value in values:
            self.append(value)

    def pop(self: inout[Self], index: int = -1) -> T:
        item = self[index]
        del self[index]
        return item

    def remove(self: inout[Self], value: T) -> None:
        at = self.index(value)
        del self[at]


class SetParts[T]:
    def __contains__(self, value: T) -> bool:
        raise NotImplementedError

    def __iter__(self) -> Iterator[T]:
        raise NotImplementedError

    def __len__(self) -> int:
        raise NotImplementedError

    @classmethod
    def _from_iterable(cls, items: own[list[T]]) -> Self:
        return cls(items)

    def __and__(self, other: Self) -> Self:
        return self._from_iterable([value for value in other if value in self])

    def __or__(self, other: Self) -> Self:
        return self._from_iterable([value for value in self] + [value for value in other])

    def __sub__(self, other: Self) -> Self:
        return self._from_iterable([value for value in self if value not in other])

    def __xor__(self, other: Self) -> Self:
        return (self - other) | (other - self)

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

    def isdisjoint(self, other: list[T]) -> bool:
        for value in other:
            if value in self:
                return False
        return True


class MutableSetParts[T](SetParts[T]):
    def remove(self: inout[Self], value: T) -> None:
        if value not in self:
            raise KeyError(value)
        self.discard(value)

    def pop(self: inout[Self]) -> T:
        for value in self:
            first = value
            break
        else:
            raise KeyError
        self.discard(first)
        return first

    def clear(self: inout[Self]) -> None:
        try:
            while True:
                self.pop()
        except KeyError:
            pass
