from dataclasses import dataclass


@dataclass
class Point:
    x: int


def main() -> None:
    a = [Point(1)]
    b = [Point(2)]
    a += b
    print(len(a), len(b))


if __name__ == "__main__":
    main()
