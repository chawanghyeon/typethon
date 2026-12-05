from dataclasses import dataclass


@dataclass
class Point:
    x: int


def main() -> None:
    a = [Point(1)]
    b = [Point(2)]
    c = a + b
    print(len(c))


if __name__ == "__main__":
    main()
