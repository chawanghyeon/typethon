from dataclasses import dataclass, field


@dataclass(frozen=True)
class Point:
    x: int
    y: int = 0


@dataclass(frozen=True)
class Shape(Point):
    name: str = "s"
    tags: list[str] = field(default_factory=list)


def main() -> None:
    s = Shape(4, name="sq")
    print(s)
    print(s == Shape(4, 0, "sq"), s == Shape(5, 0, "sq"))
    print(s.x + s.y, s.name, len(s.tags))


if __name__ == "__main__":
    main()
