from dataclasses import dataclass


@dataclass
class Point:
    x: int


def main() -> None:
    a = [Point(1), Point(2)]
    b = a[1:]
    print(len(b))


if __name__ == "__main__":
    main()
