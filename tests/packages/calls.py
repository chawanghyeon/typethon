from dataclasses import dataclass

import tinypkg
import tinypkg as tiny
from tinypkg import add as plus
from tinypkg import box


def total(n: int) -> int:
    made: int = tinypkg.box(n).plus(2, times=3).total()
    return made


def four() -> list[int]:
    return [4]


def values() -> None:
    print(box(3), tiny.VERSION, f"{box(4)!r:>8}|")
    n: int = plus(3)
    s: str = plus("a", b="b")
    print(n, s, float(plus(1, 2)), str(box(1)) + "!")
    if tinypkg.flag():
        print("flag")


def containers() -> None:
    xs = [1, 2, 3]
    print(tinypkg.size(xs.copy()), xs)
    tinypkg.shuffle(xs)
    rows: list[tuple[int, str]] = tinypkg.rows()
    for n, name in rows:
        print(n, name)
    d: dict[str, int] = tinypkg.table()
    print(d["a"], len(d), d)
    mixed: list[str] = tinypkg.names(1, "a", None, 2.5, (1, "x"), [1, "b", box(3)], {"k": None}, key=True, z=four())
    print(mixed)
    held: dict[str, list[int]] = {"a": [1]}
    print(tinypkg.names(held))
    print(tinypkg.names({"a": {1}, "b": (box(1), None)}))
    own: dict[str, int] = tinypkg.table().copy()
    own["a"] = 5
    print(own)


@dataclass
class Point:
    x: int
    label: str


def objects() -> None:
    print(tinypkg.names(Point(1, "p")))


def main() -> None:
    print(total(1))
    values()
    containers()
    objects()
