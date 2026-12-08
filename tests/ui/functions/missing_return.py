from typethon import inout, own
from dataclasses import dataclass


@dataclass
class Box:
    items: list[int]
    name: str
def take(xs: own[list[int]]) -> None:
    pass
def grow(xs: inout[list[int]]) -> None:
    xs.append(1)
def both(xs: inout[list[int]], ys: list[int]) -> None:
    pass
def look(xs: list[int]) -> int:
    return len(xs)
def f(x: int) -> int:
    if x > 0:
        return 1
def main() -> None:
    pass


if __name__ == "__main__":
    main()
