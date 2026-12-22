from dataclasses import astuple, dataclass


@dataclass
class Bag:
    items: list[int]


def main() -> None:
    print(astuple(Bag([1])))


if __name__ == "__main__":
    main()
