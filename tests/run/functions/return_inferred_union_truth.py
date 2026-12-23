from typing import Literal


class Account:
    def __init__(self, name: str, password: str) -> None:
        self.name: str = name
        self.password: str = password


def authenticate(accounts: dict[str, Account], name: str, password: str) -> Account | Literal[False]:
    if name not in accounts:
        return False
    account = accounts[name]
    if account.password != password:
        return False
    return Account(account.name, account.password)


def main() -> None:
    accounts = {"ann": Account("ann", "pw")}
    for name, password in [("ann", "pw"), ("ann", "no"), ("bob", "pw")]:
        user = authenticate(accounts, name, password)
        if not user:
            print("refused", name)
        else:
            print("welcome", user.name)


if __name__ == "__main__":
    main()
