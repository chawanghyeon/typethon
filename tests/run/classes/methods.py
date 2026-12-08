from __future__ import annotations

from dataclasses import dataclass
from typing import Self

from typethon import inout, own


@dataclass
class Account:
    owner: str
    balance: int
    log: list[str]

    def deposit(self: inout[Self], n: int) -> None:
        self.balance += n
        self.log.append("+" + str(n))

    def can_pay(self, n: int) -> bool:
        return self.balance >= n

    def pay(self: inout[Self], n: int) -> bool:
        if not self.can_pay(n):
            self.log.append("refused " + str(n))
            return False
        self.balance -= n
        self.log.append("-" + str(n))
        return True

    def summary(self) -> str:
        return self.owner + ": " + str(self.balance)

    def into_bank(self: own[Self]) -> Bank:
        return Bank([self])

    def renamed(self, owner: str) -> Account:
        return Account(owner + "", self.balance, self.log.copy())


@dataclass
class Bank:
    accounts: list[Account]

    def total(self) -> int:
        t = 0
        for a in self.accounts:
            t += a.balance
        return t

    def find(self, owner: str) -> int | None:
        for i in range(len(self.accounts)):
            if self.accounts[i].owner == owner:
                return i
        return None

    def pay_all(self: inout[Self], n: int) -> int:
        paid = 0
        for a in self.accounts:
            if a.pay(n):
                paid += 1
        return paid


def main() -> None:
    a = Account("ann", 10, [])
    a.deposit(5)
    print(a.pay(30), a.pay(12), a.summary(), a.can_pay(3))
    b = a.renamed("bea")
    b.deposit(100)
    print(a.summary(), b.summary())
    bank = Bank([a, b, Account("cy", 1, [])])
    print(bank.total(), bank.pay_all(2), bank.total())
    i = bank.find("bea")
    if i is not None:
        bank.accounts[i].deposit(1)
        print(bank.accounts[i].summary())
    print(bank.find("zed"))
    first = bank.accounts.pop(0)
    solo = first.into_bank()
    print(solo.total(), solo.accounts[0].log)


if __name__ == "__main__":
    main()
