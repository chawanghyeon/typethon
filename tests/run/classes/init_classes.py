from dataclasses import dataclass
from typing import Self

from typethon import inout, own


class Account:
    def __init__(self, owner: str, balance: int = 0) -> None:
        if balance < 0:
            raise ValueError("negative balance")
        self.owner: str = owner
        self.balance: int = balance
        self.history: list[int] = []
        self.label: str = f"{self.owner}:{self.balance}"

    def deposit(self: inout[Self], amount: int) -> None:
        self.balance += amount
        self.history.append(amount)

    def total(self) -> int:
        return self.balance + sum(self.history)


class Grid:
    def __init__(self, width: int, height: int) -> None:
        self.width: int = width
        self.height: int = height
        self.cells: list[int] = []
        for _ in range(width * height):
            self.cells.append(0)
        if width == 0:
            self.name: str = "empty"
            return
        self.name = "grid"


class Bag:
    def __init__(self, items: own[list[int]], limit: float = 0.5) -> None:
        self.items: list[int] = items
        self.size: int = len(self.items)
        self.limit: float = limit


class Ledger:
    def __init__(self) -> None:
        self.accounts: list[Account] = []
        self.main: Account = Account("bank", 100)


@dataclass
class Scaled:
    x: int
    note: str

    def __init__(self, x: int) -> None:
        self.x = x * 2
        self.note = "doubled"


def main() -> None:
    a = Account("kim", 10)
    a.deposit(5)
    b = Account(owner="lee")
    print(a.owner, a.balance, a.history, a.label, a.total())
    print(b.owner, b.balance, b.history, b.label)
    try:
        Account("x", -1)
    except ValueError as err:
        print("error:", err)
    g = Grid(2, 3)
    e = Grid(0, 4)
    print(g.name, len(g.cells), e.name, e.cells)
    bag = Bag([3, 1, 2])
    print(bag.size, bag.items, bag.limit)
    ledger = Ledger()
    ledger.accounts.append(Account("park", 7))
    print(len(ledger.accounts), ledger.accounts[0].owner, ledger.main.balance)
    s = Scaled(3)
    print(s, s == Scaled(3), s == Scaled(4))


if __name__ == "__main__":
    main()
