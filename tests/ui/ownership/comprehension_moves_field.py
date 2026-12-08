from dataclasses import dataclass


@dataclass
class Item:
    name: list[str]


def main() -> None:
    items = [Item(["a"])]
    names = [i.name for i in items]
    print(names)


if __name__ == "__main__":
    main()
