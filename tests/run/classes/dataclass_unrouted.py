from dataclasses import dataclass, field


@dataclass(frozen=True)
class Point:
    x: int
    y: int = 0


@dataclass
class Bag:
    name: str
    tags: list[str] = field(default_factory=list)


def main() -> None:
    p = Point(1)
    print(p, p == Point(1, 0), p == Point(2))
    bag = Bag("a")
    bag.tags.append("t")
    print(bag, Bag("a") == Bag("a"), Bag("b").tags)


if __name__ == "__main__":
    main()
