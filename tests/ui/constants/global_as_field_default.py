from dataclasses import dataclass

TAGS = ["a"]


@dataclass
class Item:
    tags: list[str] = TAGS


def main() -> None:
    print(Item())


if __name__ == "__main__":
    main()
