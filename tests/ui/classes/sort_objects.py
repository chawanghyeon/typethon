from dataclasses import dataclass


@dataclass
class Item:
    name: str


def main() -> None:
    xs = [Item("b"), Item("a")]
    xs.sort()


if __name__ == "__main__":
    main()
