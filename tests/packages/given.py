from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, NamedTuple

import tinypkg

from typethon import own

Level = Annotated[int, tinypkg.Mark("level")]
COUNTS: list[int] = []


@dataclass
class Item:
    name: str
    price: float = 1.5


class Pair(NamedTuple):
    a: int
    b: str


def double(n: int) -> int:
    "Twice n."
    return n * 2


def greet(name: str, times: int = 2, *rest: str, loud: bool = False, **more: int) -> str:
    """Says hello.

    Many times."""
    said = " ".join([f"hello {name}"] * times + list(rest))
    return (said.upper() if loud else said) + "".join(f" {k}={v}" for k, v in more.items())


def priced(item: Item, at: Annotated[float, tinypkg.Mark("rate")] = 2.0) -> Item:
    return Item(item.name + "!", item.price * at)


def leveled(level: Level, note: str | None = None) -> None:
    print("level", level, note)


def lost(n: int = 0) -> None:
    raise ValueError(f"lost {n}")


def noted(n: int) -> None:
    global COUNTS
    COUNTS.append(n)


def adder(n: int) -> Callable[[int], int]:
    return lambda m: m + n


def counter() -> Callable[[], int]:
    n = 0

    def up() -> int:
        nonlocal n
        n += 1
        return n

    return up


def walk(names: own[list[str]]) -> list[str]:
    def shown(name: str) -> str:
        return f"{len(names)}:{name}"

    show: Callable[[str], str] = shown
    out: list[str] = []
    for name in ["a", "b"]:
        text: str = tinypkg.apply(show, name)
        out.append(text)
    return out


def main() -> None:
    a: int = tinypkg.twice(double, 3)
    b: int = tinypkg.in_a_thread(double, 21)
    print(a, b)
    c: str = tinypkg.apply(greet, "ann")
    d: str = tinypkg.apply(greet, "bob", 1, "and", "all", loud=True, x=1, y=2)
    print(c, d, sep="\n")
    told: list[str] = [tinypkg.told(double), tinypkg.told(greet), tinypkg.told(leveled), tinypkg.told(lambda: 1)]
    print(*told, sep="\n")
    whole: int = tinypkg.apply(int, "12")
    print(whole, tinypkg.name_of(Item), tinypkg.name_of(str), tinypkg.name_of(Pair))
    e: str = tinypkg.hint(priced, "at")
    f: str = tinypkg.hint(leveled, "level")
    print(e, f)
    item: Item = tinypkg.apply(priced, Item("pen"))
    print(item)
    tinypkg.apply(leveled, 4, note="x")
    print(tinypkg.caught(lost))
    try:
        tinypkg.apply(lost, 7)
    except ValueError as err:
        print("caught", err)
    tinypkg.SIGNAL.connect(noted)
    tinypkg.SIGNAL.connect(double)
    tinypkg.SIGNAL.send(5)
    tinypkg.SIGNAL.disconnect(double)
    tinypkg.SIGNAL.send(6)
    tinypkg.SIGNAL.disconnect(noted)
    left: int = tinypkg.SIGNAL.count()
    print(COUNTS, left)
    add, up = adder(10), counter()
    g: int = tinypkg.apply(add, 5)
    tinypkg.apply(up)
    h: int = tinypkg.in_a_thread(up)
    print(g, h, up())
    print(walk(["x", "y", "z"]))
    i: bool = tinypkg.same(double, double)
    j: bool = tinypkg.same(add, add)
    k: str = tinypkg.tagged(double)
    print(i, j, k)
    n: int = tinypkg.apply(lambda: 4)
    print(n)
