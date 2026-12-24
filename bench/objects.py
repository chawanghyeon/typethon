from typing import Self

from typethon import inout


class Account:
    def __init__(self, number: int, balance: int) -> None:
        self.number: int = number
        self.balance: int = balance
        self.changes: int = 0

    def deposit(self: inout[Self], amount: int) -> None:
        self.balance += amount
        self.changes += 1

    def close_month(self: inout[Self]) -> int:
        return 0


class Savings(Account):
    def __init__(self, number: int, balance: int, rate: int) -> None:
        super().__init__(number, balance)
        self.rate: int = rate

    def close_month(self: inout[Self]) -> int:
        interest = self.balance * self.rate // 1200
        self.balance += interest
        self.changes += 1
        return interest


class Checking(Account):
    def __init__(self, number: int, balance: int, fee: int) -> None:
        super().__init__(number, balance)
        self.fee: int = fee

    def close_month(self: inout[Self]) -> int:
        if self.balance >= 5000:
            return 0
        self.balance -= self.fee
        self.changes += 1
        return -self.fee


def make_accounts(n: int, seed: int) -> list[Account]:
    accounts: list[Account] = []
    for number in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        balance = seed // 65536 % 10000
        kind = seed % 5
        if kind < 2:
            accounts.append(Savings(number, balance, 1 + seed % 7))
        elif kind < 4:
            accounts.append(Checking(number, balance, 5 + seed % 11))
        else:
            accounts.append(Account(number, balance))
    return accounts


def run_year(accounts: inout[list[Account]]) -> int:
    paid = 0
    for month in range(12):
        for account in accounts:
            amount = month * 10 + account.number % 100
            account.deposit(amount)
            paid += account.close_month()
    return paid


def main() -> None:
    n_accounts = 10000
    accounts = make_accounts(n_accounts, 42)
    paid = run_year(accounts)
    balance = 0
    changes = 0
    for account in accounts:
        balance += account.balance
        changes += account.changes
    print(paid, balance, changes)


if __name__ == "__main__":
    main()
