from dataclasses import dataclass, field


@dataclass
class Item:
    name: str = field(default="", hash=False)


def main() -> None:
    print(Item())


if __name__ == "__main__":
    main()
