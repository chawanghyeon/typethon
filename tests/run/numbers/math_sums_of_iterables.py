import math
from dataclasses import dataclass


@dataclass
class P:
    x: int
    y: float


def half(n: int) -> float:
    return n / 2


def mean(d: dict[str, float]) -> float:
    return math.fsum(d.values()) / len(d)


def main() -> None:
    ps = [P(1, 0.5), P(2, 0.25)]
    d = {"a": 0.1, "b": 0.2, "c": 0.3}
    print(math.fsum(p.y for p in ps), math.prod(p.x for p in ps), math.fsum(p.x for p in ps))
    print(math.fsum({1, 2}), math.fsum((1.0, 2.5)), math.fsum((0.1, 0.2)), mean(d), math.prod(range(1, 6)))
    print(half(3), math.fsum(x * y for x in (1, 2) for y in (0.1, 0.2) if x > 0))
    print(
        math.prod((p.y for p in ps), start=1.0), math.prod(n for n in range(0) if n), math.fsum(v for v in d.values())
    )
    print(math.sqrt(math.fsum((a - b) ** 2 for a, b in zip([1.0, 2.0], [4.0, 6.0], strict=True))))
    rows = [[1, 2], [3]]
    print([math.prod(n + 1 for n in row) for row in rows])


if __name__ == "__main__":
    main()
