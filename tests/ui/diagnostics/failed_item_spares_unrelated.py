from dataclasses import dataclass


@dataclass
class Point:
    x: Missing


def uses(p: Point) -> int:
    return p.x


def moves() -> None:
    zs = [1]
    total = zs
    print(zs, total)


def typed() -> int:
    return "a"


def main() -> None:
    moves()
    print(typed())


if __name__ == "__main__":
    main()
