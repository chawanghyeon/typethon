from dataclasses import dataclass


@dataclass
class Point:
    x: float


def half(x: float) -> float:
    return x / 2


def shifted(n: int) -> float:
    return n + 1


def main() -> None:
    n = 3
    print(half(5), half(-2.5))
    print(half(n))
    print(half(n * 2))
    print(Point(-4))
    a: float = 5
    b = 1.5
    b = n
    c: float | None = 7
    xs = [1.5, 2]
    ys: dict[str, float] = {"a": 1}
    zs: list[float] = [1, 2.5]
    print(a, b, c, xs, ys, zs, shifted(2))


if __name__ == "__main__":
    main()
