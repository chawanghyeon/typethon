from dataclasses import dataclass


@dataclass
class Item:
    name: str
    level: int


def made(n: int) -> list[Item]:
    return [Item(str(k), k) for k in range(n)]


def main() -> None:
    items = made(3)
    kept = [x for x in items if x.level > 0]
    for n in range(2):
        inner = made(n + 4)
        other = [x for x in inner if x.level > 1]
        kept = other
    print(kept[0].name)


if __name__ == "__main__":
    main()
