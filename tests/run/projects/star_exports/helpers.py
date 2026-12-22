from dataclasses import dataclass

__all__ = ["Pair", "double"]


@dataclass
class Pair:
    a: int
    b: int


def double(n: int) -> int:
    return n * 2


def triple(n: int) -> int:
    return n * 3
