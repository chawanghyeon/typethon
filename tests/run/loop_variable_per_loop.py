from dataclasses import dataclass

from typethon import inout


@dataclass
class Account:
    owner: str
    balance: int


def deposit(a: inout[Account], n: int) -> None:
    a.balance += n


def main() -> None:
    accounts = [Account("ann", 10), Account("bob", 30)]
    richest = accounts[0]
    for a in accounts:
        if a.balance > richest.balance:
            richest = a
    print(richest.owner)
    for a in accounts:
        deposit(a, 1)
    for a in ["x", "yy"]:
        print(a, len(a))
    for i, a in enumerate(accounts):
        print(i, a.owner, a.balance)
    total = 0
    for a in accounts:
        total += a.balance
    print(total)


if __name__ == "__main__":
    main()
