from __future__ import annotations

from dataclasses import dataclass

from typethon import inout, own


@dataclass
class Point:
    x: float
    y: float


def push_twice(v: inout[list[int]], n: int) -> None:
    v.append(n)
    v.append(n)


def total(v: list[int]) -> int:
    s = 0
    for x in v:
        s += x
    return s


def keep(names: inout[list[str]], name: own[str]) -> None:
    names.append(name)


def main() -> None:
    nums = [1, 2, 3]
    backup = nums.copy()
    push_twice(nums, 4)
    print(nums, backup, total(nums))
    names: list[str] = []
    greeting = "hello"
    keep(names, "hi")
    keep(names, greeting + ", world")
    keep(names, greeting)
    print(names, len(names))
    p = Point(1.5, -2.0)
    p.x *= 2.0
    print(p.x, p.y, 7 // -2, 7 % -2, 1 / 4, str(10) + "!")


if __name__ == "__main__":
    main()
