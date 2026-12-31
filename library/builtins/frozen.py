from typing import Self

from typethon import borrow, inout, own

__all__ = ["frozenset"]


@counted
class frozenset[T]:
    def __init__(self, shares: bool = False) -> None:
        self.held: Raw[set[T]] = raw_none()
        self.holders: Raw[int] = raw_none()
        self.is_made: bool = not shares
        if not shares:
            items: set[T] = set()
            self.held = raw_new(1)
            raw_put(self.held, 0, items)
            self.holders = raw_new(1)
            raw_put(self.holders, 0, 1)

    @inner
    def __del__(self: inout[Self]) -> None:
        if not self.is_made:
            return
        self.is_made = False
        left = raw_at(self.holders, 0) - 1
        raw_put(self.holders, 0, left)
        if left == 0:
            raw_drop(self.held, 0)
            raw_free(self.held)
            raw_free(self.holders)

    @inner
    def __share__(self) -> frozenset[T]:
        made: frozenset[T] = frozenset(True)
        raw_put(self.holders, 0, raw_at(self.holders, 0) + 1)
        made.held = self.held
        made.holders = self.holders
        made.is_made = True
        return made

    @inner
    def __copy__(self) -> frozenset[T]:
        return frozen(self.thawed().__copy__())

    def copy(self) -> frozenset[T]:
        return self.__share__()

    @inner
    def thawed(self) -> borrow[set[T]]:
        return raw_at(self.held, 0)

    @inner
    def fill_set(self, out: inout[set[T]]) -> None:
        out.update(self.thawed())

    def __len__(self) -> int:
        return self.thawed().size

    @inner
    def next_spot(self, at: int) -> int:
        return self.thawed().next_spot(at)

    @inner
    def at_spot(self, at: int) -> borrow[T]:
        return self.thawed().at_spot(at)

    def __contains__(self, item: T) -> bool:
        return item in self.thawed()

    def union(self, other: set[T]) -> frozenset[T]:
        return frozen(self.thawed().union(other))

    def intersection(self, other: set[T]) -> frozenset[T]:
        return frozen(self.thawed().intersection(other))

    def difference(self, other: set[T]) -> frozenset[T]:
        return frozen(self.thawed().difference(other))

    def symmetric_difference(self, other: set[T]) -> frozenset[T]:
        return frozen(self.thawed().symmetric_difference(other))

    def __or__(self, other: set[T]) -> frozenset[T]:
        return self.union(other)

    def __and__(self, other: set[T]) -> frozenset[T]:
        return self.intersection(other)

    def __sub__(self, other: set[T]) -> frozenset[T]:
        return self.difference(other)

    def __xor__(self, other: set[T]) -> frozenset[T]:
        return self.symmetric_difference(other)

    def issubset(self, other: set[T]) -> bool:
        return self.thawed().issubset(other)

    def issuperset(self, other: set[T]) -> bool:
        return self.thawed().issuperset(other)

    @steps
    def isdisjoint(self, other: set[T]) -> bool:
        return self.thawed().isdisjoint(other)

    def __eq__(self, other: frozenset[T]) -> bool:
        return self.thawed() == other.thawed()

    def __le__(self, other: set[T]) -> bool:
        return self.thawed() <= other

    def __lt__(self, other: set[T]) -> bool:
        return self.thawed() < other

    def __ge__(self, other: set[T]) -> bool:
        return self.thawed() >= other

    def __gt__(self, other: set[T]) -> bool:
        return self.thawed() > other

    def __hash__(self) -> int:
        held = self.thawed()
        whole = 0
        at = held.next_spot(-1)
        while at >= 0:
            hash = raw_at(held.hashes, at)
            whole ^= raw_wrap_mul((hash ^ 89869747) ^ raw_wrap_mul(hash, 65536), 3644798167)
            at = held.next_spot(at)
        whole ^= raw_wrap_mul(held.size + 1, 1927868237)
        whole ^= ((whole >> 11) & 9007199254740991) ^ ((whole >> 25) & 549755813887)
        whole = raw_wrap_add(raw_wrap_mul(whole, 69069), 907133923)
        return 590923713 if whole == -1 else whole

    @inner
    def __show__(self, out: inout[TextMaker]) -> None:
        if self.thawed().size == 0:
            out.add("frozenset()")
            return
        out.add("frozenset(")
        raw_show(self.thawed(), out)
        out.add(")")


def frozen[T](items: own[set[T]]) -> frozenset[T]:
    made: frozenset[T] = frozenset()
    before = raw_take(made.held, 0)
    raw_put(made.held, 0, items)
    return made
