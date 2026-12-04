from __future__ import annotations

from dataclasses import dataclass

from typethon import inout


@dataclass
class Account:
    owner: str
    balance: int
    history: list[str]


def deposit(acct: inout[Account], amount: int) -> None:
    acct.balance += amount
    acct.history.append("deposit " + str(amount))


def main() -> None:
    accounts = [Account("kim", 100, []), Account("lee", 50, [])]
    first = accounts[0]
    deposit(first, 25)
    first.balance -= 5
    print(first.owner, first.balance, first.history)
    notes = accounts[1].history
    notes.append("opened")
    for a in accounts:
        print(a.owner, a.balance, a.history)
    rows = [[1], [2]]
    row = rows[0]
    row.append(3)
    print(rows)
    groups: dict[str, list[int]] = {"a": [1]}
    group = groups["a"]
    group.append(2)
    print(groups)


if __name__ == "__main__":
    main()
