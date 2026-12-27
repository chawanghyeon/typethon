from dataclasses import dataclass


def make(size: int) -> "Élan":
    return Élan(size)


def widest(given: "list[Élan]") -> int:
    return max(e.size for e in given)


@dataclass
class Élan:
    size: int
