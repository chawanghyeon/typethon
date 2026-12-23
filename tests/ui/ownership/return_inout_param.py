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
def f(xs: inout[list[int]]) -> list[int]:
    ys = [xs]
    return ys[0].copy()
def main() -> None:
    pass


if __name__ == "__main__":
    main()
