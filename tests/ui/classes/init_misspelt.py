class Account:
    def _init_(self, owner: str, balance: int) -> None:
        self.owner = owner
        self.balance = balance

    def describe(self) -> str:
        return f"{self.owner} has {self.balance}"


def main() -> None:
    account = Account("Ann", 10)
    print(account.describe())


if __name__ == "__main__":
    main()
