from dataclasses import dataclass
from typing import Self

from typethon import inout


@dataclass
class V:
    n: int

    def __add__(self, other: "V") -> "V":
        return V(self.n + other.n)


class Account:
    def __init__(self, owner: str) -> None:
        self.owner: str = owner
        self.stored: int = 0

    @property
    def balance(self) -> int:
        print("read", self.owner)
        return self.stored

    @balance.setter
    def balance(self: inout[Self], value: int) -> None:
        print("write", self.owner, value)
        self.stored = value

    @property
    def title(self) -> str:
        return self.owner

    @title.setter
    def title(self: inout[Self], value: str) -> None:
        self.owner = value.strip()

    @property
    def size(self) -> V:
        return V(self.stored)

    @size.setter
    def size(self: inout[Self], value: V) -> None:
        self.stored = value.n

    def earn(self: inout[Self], amount: int) -> None:
        self.balance += amount
        self.balance *= 2


@dataclass
class Bank:
    main: Account
    others: list[Account]


def index(i: int) -> int:
    print("index", i)
    return i


def amount(n: int) -> int:
    print("amount", n)
    return n


def main() -> None:
    a = Account("ann")
    a.balance += 5
    a.balance -= amount(2)
    a.earn(4)
    a.title += "e  "
    a.size += V(1)
    print(a.stored, a.owner)
    bank = Bank(Account("x"), [Account("y"), Account("z")])
    bank.main.balance += 1
    bank.others[index(1)].balance += amount(7)
    bank.others[index(0)].balance = amount(8)
    bank.others[-1].title += "z"
    print(bank.main.stored, [o.stored for o in bank.others], [o.owner for o in bank.others])


if __name__ == "__main__":
    main()
