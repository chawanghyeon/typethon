from typing import Self

from typethon import borrow, inout, own

__all__ = []


@handle
class Cell[S]:
    def __init__(self, spot: Raw[S], holders: Raw[int]) -> None:
        self.spot: Raw[S] = spot
        self.holders: Raw[int] = holders

    def __share__(self) -> Cell[S]:
        raw_put(self.holders, 0, raw_at(self.holders, 0) + 1)
        return Cell(self.spot, self.holders)

    @inner
    def at(self) -> borrow[S]:
        return raw_at(self.spot, 0)

    def __del__(self: inout[Self]) -> None:
        left = raw_at(self.holders, 0) - 1
        raw_put(self.holders, 0, left)
        if left == 0:
            raw_drop(self.spot, 0)
            raw_free(self.spot)
            raw_free(self.holders)


def cell[S](held: own[S]) -> Cell[S]:
    spot: Raw[S] = raw_new(1)
    holders: Raw[int] = raw_new(1)
    raw_put(spot, 0, held)
    raw_put(holders, 0, 1)
    return Cell(spot, holders)
