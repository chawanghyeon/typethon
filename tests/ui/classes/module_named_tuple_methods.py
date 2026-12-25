from typing import NamedTuple


class Shape(NamedTuple):
    sides: int

    def double(self) -> int:
        return self.sides * 2


class _Hidden(NamedTuple):
    sides: int

    def double(self) -> int:
        return self.sides * 2


def doubled(n: int) -> int:
    return _Hidden(n).double() + Shape(n).double()
