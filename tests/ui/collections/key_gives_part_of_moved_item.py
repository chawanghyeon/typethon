from dataclasses import dataclass


@dataclass(order=True)
class Size:
    count: int


@dataclass
class Box:
    name: str
    size: Size


def boxes() -> list[Box]:
    return [Box("a", Size(3)), Box("b", Size(1))]


def main() -> None:
    kept = boxes()
    print([b.name for b in sorted(kept, key=lambda b: b.size)])
    print([b.name for b in sorted(boxes(), key=lambda b: b.size)])
    kept.sort(key=lambda b: b.size)
    print(kept)


if __name__ == "__main__":
    main()
