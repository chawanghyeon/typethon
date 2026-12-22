from dataclasses import dataclass


@dataclass
class Item:
    name: str


items = {"a": Item("a")}


def find(key: str) -> Item:
    first: int = "one"
    return items[key]


def show(key: str) -> str:
    return find(key).name


def main() -> None:
    print(show("a"))


if __name__ == "__main__":
    main()
