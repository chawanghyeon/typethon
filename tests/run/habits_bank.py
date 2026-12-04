from __future__ import annotations

from dataclasses import dataclass

from typethon import inout


@dataclass
class Account:
    owner: str
    balance: int
    history: list[str]


def find(accounts: list[Account], owner: str) -> int | None:
    for i, a in enumerate(accounts):
        if a.owner == owner:
            return i
    return None


def deposit(acct: inout[Account], amount: int) -> None:
    acct.balance += amount
    acct.history.append("deposit " + str(amount))


def transfer(accounts: inout[list[Account]], src: str, dst: str, amount: int) -> bool:
    a = find(accounts, src)
    b = find(accounts, dst)
    if a is None or b is None or accounts[a].balance < amount:
        return False
    accounts[a].balance -= amount
    accounts[b].balance += amount
    accounts[a].history.append("sent " + str(amount))
    accounts[b].history.append("received " + str(amount))
    return True


def main() -> None:
    accounts = [Account("kim", 100, []), Account("lee", 50, [])]
    first = accounts[0]
    deposit(first, 25)
    print(transfer(accounts, "kim", "lee", 70))
    print(transfer(accounts, "lee", "park", 10))
    for a in accounts:
        print(a.owner, a.balance, a.history)
    richest = 0
    for i, a in enumerate(accounts):
        if a.balance > accounts[richest].balance:
            richest = i
    print(accounts[richest].owner)


if __name__ == "__main__":
    main()
