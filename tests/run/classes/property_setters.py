from typing import Self

from typethon import inout


class Account:
    def __init__(self, owner: str) -> None:
        self.owner: str = owner
        self.history: list[str] = []
        self.stored: int = 0

    @property
    def balance(self) -> int:
        return self.stored

    @balance.setter
    def balance(self: inout[Self], value: int) -> None:
        self.history.append(f"{self.stored}->{value}")
        self.stored = value

    @property
    def title(self) -> str:
        return self.owner

    @title.setter
    def title(self: inout[Self], value: str) -> None:
        self.owner = value.strip()


def deposit(a: inout[Account], amount: int) -> None:
    a.balance = a.balance + amount


def main() -> None:
    acct = Account("ann")
    acct.balance = 5
    deposit(acct, 7)
    acct.title = "  bob "
    print(acct.balance, acct.title, acct.history)
    accounts = [Account("x"), Account("y")]
    accounts[1].balance = 3
    print([a.balance for a in accounts], accounts[1].history)


if __name__ == "__main__":
    main()
