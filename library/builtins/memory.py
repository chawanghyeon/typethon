from typethon import borrow, inout, own


def raw_none[T]() -> Raw[T]: ...


def raw_new[T](count: int) -> Raw[T]: ...


def raw_grown[T](items: Raw[T], count: int) -> Raw[T]: ...


def raw_half[T](items: Raw[T], at: int) -> int: ...


def raw_half_put[T](items: Raw[T], at: int, value: int) -> None: ...


def raw_free[T](items: Raw[T]) -> None: ...


def raw_put[T](items: Raw[T], at: int, item: own[T]) -> None: ...


def raw_take[T](items: Raw[T], at: int) -> T: ...


def raw_at[T](items: Raw[T], at: int) -> borrow[T]: ...


def raw_spot[T](place: inout[T]) -> Raw[T]: ...


def raw_shares[T](items: Raw[T]) -> bool: ...


def raw_ranked[T](items: Raw[T]) -> int: ...


def raw_rank[T](items: Raw[T], at: int, word: int) -> int: ...


def raw_nan[T](items: Raw[T], at: int) -> bool: ...


def sort_ranks(ranks: Raw[int], count: int, reverse: bool) -> None: ...


def raw_drop[T](items: Raw[T], at: int) -> None: ...


def raw_move[T](items: Raw[T], to: int, start: int, count: int) -> None: ...


def raw_send[T](into: Raw[T], to: int, items: Raw[T], start: int, count: int) -> None: ...


def raw_own[T](place: Raw[T]) -> None: ...


def raw_is[T](left: T, right: T) -> bool: ...


def exchanged[T](place: inout[T], new: own[T]) -> T:
    spot = raw_spot(place)
    old = raw_take(spot, 0)
    raw_put(spot, 0, new)
    return old


def swapped[T](left: Raw[T], right: Raw[T]) -> None:
    one = raw_take(left, 0)
    other = raw_take(right, 0)
    raw_put(left, 0, other)
    raw_put(right, 0, one)
