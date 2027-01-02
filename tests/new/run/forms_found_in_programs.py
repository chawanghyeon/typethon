import sys
from collections import Counter
from collections.abc import Iterable


class Shape:
    def __init__(self, side: int) -> None:
        self.side: int = side

    def area(self) -> int:
        return self.side * self.side


class Table:
    def __init__(self, size: int) -> None:
        self.size: int = size

    def update(self, items: Iterable[str]) -> str:
        return "".join(f"{item:>{self.size}}" for item in items)


BASE = "data"


def labelled(n: int, name: str = f"{BASE}-{1:03}") -> str:
    return f"{name}:{n}"


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    shape = Shape(3)
    print(hasattr(shape, "side"), shape.area() if hasattr(shape, "area") else 0)
    counts: Counter[str] = Counter()
    counts.update(word[0] for word in ["tree", "ant", "table"])
    counts.update(n for n in ["t", "z"] if n != "z")
    print(counts)
    print(Table(3).update(word.upper() for word in ["a", "b"]), labelled(4), labelled(5, "x"))


if __name__ == "__main__":
    main()
