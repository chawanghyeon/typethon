from dataclasses import astuple, dataclass


class Coin:
    def __init__(self, n: int) -> None:
        self.n: int = n


@dataclass
class Bag:
    items: list[Coin]


def main() -> None:
    print(astuple(Bag([Coin(1)])))


if __name__ == "__main__":
    main()
