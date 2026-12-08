from dataclasses import dataclass

from typethon import inout


@dataclass
class Account:
    owner: str
    balance: int


def deposit(a: inout[Account], n: int) -> None:
    a.balance += n


def top(xs: list[Account]) -> str:
    best = xs[0]
    for a in xs:
        if a.balance > best.balance:
            best = a
    return str(best.owner)


def main() -> None:
    accounts = [Account("ann", 10), Account("bob", 30), Account("cy", 20)]
    richest = accounts[0]
    for a in accounts:
        if a.balance > richest.balance:
            richest = a
    print(richest.owner, richest.balance)
    for b in accounts:
        same = b
        deposit(same, 1)
        print(same.owner, same.balance)
    print(top(accounts))
    accounts.append(Account("dee", 5))
    print(len(accounts))


if __name__ == "__main__":
    main()
