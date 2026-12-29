from __future__ import annotations

from dataclasses import dataclass, field

SIZE = 2


@dataclass
class Node:
    name: str
    kids: list[Node] = field(default_factory=lambda: [Node(c, []) for c in "ab"])
    keys: dict[str, list[int]] = field(kw_only=True, default_factory=lambda: {c: [SIZE] for c in "xy"})


@dataclass
class Sub(Node):
    seen: set[int] = field(default_factory=lambda: {n * n for n in range(4) if n % 2})
    parts: tuple[int, ...] = field(default_factory=lambda: tuple(n for n in range(3)))
    order: list[int] = field(default_factory=lambda: sorted([3, 1, 2], key=lambda n: -n))


@dataclass
class Bad:
    marks: list[int] = field(default_factory=lambda: [10 // n for n in range(2)])


def main() -> None:
    a, b = Sub("a"), Sub("b", keys={})
    a.kids[0].name = "z"
    a.keys["x"].append(3)
    print(a)
    print(b, a == b)
    try:
        Bad()
    except ZeroDivisionError as e:
        print(e)


if __name__ == "__main__":
    main()
