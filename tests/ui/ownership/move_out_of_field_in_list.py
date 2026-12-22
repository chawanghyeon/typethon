from typethon import inout, own
from dataclasses import dataclass


@dataclass
class Box:
    items: list[int]
    name: list[str]
def take(xs: own[list[int]]) -> None:
    pass
def grow(xs: inout[list[int]]) -> None:
    xs.append(1)
def both(xs: inout[list[int]], ys: list[int]) -> None:
    pass
def look(xs: list[int]) -> int:
    return len(xs)
def give(b: Box) -> None:
    zs = [b.items[0]]
    names = [b.name]
def main() -> None:
    give(Box([1], ['a']))


if __name__ == "__main__":
    main()
