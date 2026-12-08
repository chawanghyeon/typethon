from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Account:
    owner: str
    balance: int


def find(accounts: list[Account], owner: str) -> int | None:
    for i in range(len(accounts)):
        if accounts[i].owner == owner:
            return i
    return None


def can_pay(accounts: list[Account], src: str, dst: str, amount: int) -> bool:
    a = find(accounts, src)
    b = find(accounts, dst)
    if a is None or b is None or accounts[a].balance < amount:
        return False
    return a != b


def label(n: int | None) -> str:
    return "none" if n is None else str(n + 1)


def both(a: int | None, b: int | None) -> int:
    if not (a is None or b is None):
        return a + b
    if a is not None and a > 0:
        return a
    return -1 if b is None else b


def main() -> None:
    accounts = [Account("kim", 100), Account("lee", 50)]
    print(
        can_pay(accounts, "kim", "lee", 10), can_pay(accounts, "kim", "park", 1), can_pay(accounts, "kim", "lee", 500)
    )
    print(label(None), label(4))
    print(both(1, 2), both(3, None), both(None, 5), both(None, None))


if __name__ == "__main__":
    main()
