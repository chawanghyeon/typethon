import asyncio
from collections.abc import AsyncGenerator, Iterator
from contextlib import asynccontextmanager, closing, contextmanager
from dataclasses import dataclass


@dataclass
class Loud:
    name: str
    size: int

    def __del__(self) -> None:
        print("del", self.name)


@dataclass
class Box:
    item: Loud


class Door:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def close(self) -> None:
        print("closed", self.name)

    def __del__(self) -> None:
        print("del door", self.name)


class Maker:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __enter__(self) -> Loud:
        return Loud(self.name + "!", 0)

    def __exit__(self, *exc: object) -> None:
        print("exit", self.name)

    def __del__(self) -> None:
        print("del maker", self.name)


class Failed(Exception):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name: str = name

    def __del__(self) -> None:
        print("del", self.name)


@contextmanager
def span(item: Loud) -> Iterator[int]:
    print("open", item.name)
    yield item.size
    print("close", item.name)


@asynccontextmanager
async def turn(item: Loud) -> AsyncGenerator[int, None]:
    print("open", item.name)
    yield item.size
    print("close", item.name)


def make(i: int) -> Loud:
    return Loud("abc"[i], i)


def matched() -> None:
    for i in range(3):
        match make(i):
            case Loud(name=n, size=0):
                print("zero", n)
                continue
            case Loud(name=n, size=k) if k > 1:
                print("big", n, k)
            case Loud(name=n):
                print("other", n)
        print("after", i)
    while True:
        match make(1):
            case Loud(name=n):
                print("stop at", n)
                break
    print("after the loop")


def found(wanted: int) -> str:
    for i in range(3):
        match make(i):
            case Loud(name=n, size=k) if k == wanted:
                return n
            case _:
                print("not", i)
    return "none"


def part_kept() -> None:
    match Box(Loud("part", 1)):
        case Box(item=x):
            print("in the case", x.name)
    print("after the case")


def whole_kept() -> None:
    match make(2):
        case Loud() as c:
            print("whole", c.name)
    print("after the whole")


def entered() -> None:
    with Maker("a") as item:
        print("body", item.name)
    print("after a")


def spanned() -> None:
    for name in ("aa", "bbb"):
        with span(Loud(name, len(name))) as n:
            print("body", n)
        print("after", name)


def returned() -> int:
    with span(Loud("early", 5)) as n:
        return n


def closed() -> None:
    with closing(Door("front")):
        print("inside")
    print("after the door")


def grouped() -> None:
    for name in ("one", "two"):
        try:
            raise ExceptionGroup("g", [Failed(name), ValueError("v")])
        except* Failed as eg:
            print("failed", len(eg.exceptions))
        except* ValueError as eg:
            print("value", len(eg.exceptions))
        print("after", name)


async def waited() -> None:
    async with turn(Loud("async", 3)) as n:
        print("inside", n)
    print("after async")


def main() -> None:
    matched()
    print(found(1), found(7))
    part_kept()
    whole_kept()
    entered()
    spanned()
    print(returned())
    closed()
    grouped()
    asyncio.run(waited())
    print("end")


if __name__ == "__main__":
    main()
