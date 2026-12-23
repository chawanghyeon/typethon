import asyncio
from collections import Counter
from dataclasses import dataclass
from typing import Self

from typethon import inout


@dataclass
class V:
    n: int

    def __add__(self, other: "V") -> "V":
        return V(self.n + other.n)


@dataclass
class Holder:
    v: V


class Totals:
    def __init__(self) -> None:
        self.counts: Counter[str] = Counter()

    async def add(self: inout[Self], word: str) -> None:
        self.counts[await key(word)] += await value(2)


async def index(i: int) -> int:
    print("index", i)
    await asyncio.sleep(0)
    return i


async def key(k: str) -> str:
    print("key", k)
    await asyncio.sleep(0)
    return k


async def value(n: int) -> int:
    print("value", n)
    await asyncio.sleep(0)
    return n


async def made(n: int) -> V:
    print("made", n)
    await asyncio.sleep(0)
    return V(n)


async def main() -> None:
    totals = Totals()
    await totals.add("a")
    await totals.add("a")
    print(totals.counts["a"])
    xs = [Holder(V(1)), Holder(V(2))]
    xs[await index(1)].v += await made(3)
    ys = [V(1), V(2)]
    ys[await index(0)] += await made(4)
    ys[1] += ys[await index(0)]
    print(xs, ys)


if __name__ == "__main__":
    asyncio.run(main())
