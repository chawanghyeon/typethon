from dataclasses import dataclass


@dataclass
class Account:
    owner: str
    balance: int


def main() -> None:
    accounts = [Account("ann", 10), Account("bob", 30)]
    richest = accounts[0]
    for a in accounts:
        if a.balance > richest.balance:
            richest = a
    accounts.append(Account("dee", 5))
    print(richest.owner)


if __name__ == "__main__":
    main()
