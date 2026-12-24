from dataclasses import dataclass


@dataclass
class Shape:
    name: str


@dataclass
class Circle(Shape):
    radius: float


def size(data: bytes, text: str, n: int, rates: list[float]) -> int:
    assert isinstance(data, bytes)
    assert isinstance(rates, list) and len(data) < 100
    if not isinstance(text, str):
        return -2
    elif n == 7:
        return 7
    if n == 1:
        return 1
    elif isinstance(n, int):
        # every other number
        n = n + 1
    else:
        n = 0
    return n + len(data)


def never(names: dict[str, int], count: int, whole: tuple[int, int]) -> int:
    if isinstance(whole, str):
        return -1
    if isinstance(names, dict) or count > 3:
        count = count + len(names)
    return count


def ratio(x: float) -> float:
    if isinstance(x, int):
        return 0.0
    return x / 2


def name_of(shape: Shape) -> str:
    return shape.name if isinstance(shape, Shape) else "none"


def marked(text: str, first: bool) -> bool:
    assert first
    assert isinstance(first, bool)  # noqa: E702
    empty = text == "" and first
    kept = first and isinstance(text, str)
    return empty or kept


def chosen(names: set[str], first: bool, kept: bool) -> bool:
    return kept or (isinstance(names, set) and (first if kept else len(names) > 1))


def main() -> None:
    rates = [0.5]
    print(size(b"abc", "de", 1, rates), size(b"abc", "de", 7, rates), size(b"abc", "de", 4, rates))
    print(never({"a": 1}, 1, (1, 2)), marked("a", True), marked("", True))
    print(chosen({"a", "b"}, True, False), chosen({"a"}, False, False))
    print(ratio(3.0), name_of(Circle("c", 1.0)), name_of(Shape("s")))
    plain = Shape("s")
    print(isinstance(plain, Circle), plain.name)


if __name__ == "__main__":
    main()
