from typethon import borrow
from typethon import inout
from typing import Self
from dataclasses import dataclass


@dataclass
class V:
    name: str

    def __add__(self, other: "V") -> "V":
        return V(self.name + other.name)


@dataclass
class Holder:
    v: V


class Shop:
    def __init__(self) -> None:
        self.asked: int = 0
        self.rows: list[Holder] = [Holder(V("pen")), Holder(V("ink"))]
        self.table: dict[str, Holder] = {"a": Holder(V("x"))}

    def first(self: inout[Self]) -> borrow[V]:
        self.asked += 1
        return self.rows[0].v

    def add(self: inout[Self]) -> None:
        old = self.table["a"].v
        self.table["a"].v += V("y")
        print(old, self.table)


def item() -> None:
    rows = [Holder(V("a")), Holder(V("b"))]
    old = rows[0].v
    rows[0].v += V("c")
    print(old, rows)


def lent() -> None:
    shop = Shop()
    kept = shop.first()
    shop.rows[0].v += V("cap")
    print(kept, shop.rows)


def looped() -> None:
    rows = [Holder(V("one")), Holder(V("two"))]
    for row in rows:
        v = row.v
        rows[0].v += V("!")
        print(v)


def counted() -> None:
    rows = [Holder(V("a")), Holder(V("b"))]
    for i, row in enumerate(rows):
        rows[0].v += V("!")
        print(i, row)


def main() -> None:
    Shop().add()
    item()
    lent()
    looped()
    counted()


if __name__ == "__main__":
    main()
