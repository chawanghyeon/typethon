from dataclasses import dataclass


@dataclass
class Account:
    owner: str
    balance: int = 0

    def __init__(self, owner: str) -> None:
        self.owner = owner.title()


def main() -> None:
    a, b = Account("ann"), Account("ann")
    print(a, a == b)
    b.balance += 5
    print(b, a == b, a.balance)


if __name__ == "__main__":
    main()
