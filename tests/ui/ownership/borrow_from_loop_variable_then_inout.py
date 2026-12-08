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
    deposit(richest, 100)


if __name__ == "__main__":
    main()
