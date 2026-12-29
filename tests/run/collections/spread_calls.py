from dataclasses import dataclass, field


@dataclass
class Walk:
    trail: list[tuple[int, int]] = field(default_factory=list)
    here: tuple[int, int] = (0, 0)


def near(x: int, y: int) -> int:
    return x * 10 + y


def show(*xs: str) -> None:
    print(xs)


def main() -> None:
    names = ["b", "a"]
    print(*map(str.upper, names), sep="/")
    print(*filter(None, [0, 1, 2]), [*map(len, names)])
    print(*(n + "!" for n in names))
    show(*map(str.upper, names))
    show(*(n for n in names))
    walk = Walk([(5, 6)], (7, 8))
    trail, spots, i = [(1, 2), (3, 4)], {"a": (9, 1)}, 0
    print(near(*trail[-1]), near(*trail[i + 1]), near(*walk.trail[-1]), near(*walk.here), near(*spots["a"]))


if __name__ == "__main__":
    main()
