import asyncio
from dataclasses import dataclass, field

from typethon import borrow, inout


@dataclass
class Item:
    name: str
    tags: list[str] = field(default_factory=list)


items = {"a": Item("a"), "b": Item("b")}


def find(key: str) -> borrow[Item]:
    global items
    return items[key]


def forget(key: str) -> None:
    global items
    items.pop(key)


async def waiting() -> None:
    one = find("a")
    await asyncio.sleep(0)
    print(one)


def through_a_call() -> None:
    one = find("a")
    forget("a")
    print(one)


def direct() -> None:
    global items
    one = find("a")
    items["c"] = Item("c")
    print(one)


def kept(rows: inout[list[Item]]) -> None:
    rows.append(find("a"))


def two_changing() -> None:
    a = find("a")
    b = find("b")
    a.tags.append("x")
    b.tags.append("x")


def of_a_local() -> list[int]:
    rows = [[1], [2]]
    return rows[0]


async def main() -> None:
    await waiting()
    through_a_call()
    direct()
    kept([])
    two_changing()
    print(of_a_local())


if __name__ == "__main__":
    asyncio.run(main())
