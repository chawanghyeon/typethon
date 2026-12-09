from dataclasses import dataclass


@dataclass
class Point:
    x: int
    y: int


def main() -> None:
    p = Point(1, 2)
    match p:
        case Point(1, 2, 3):
            print("three")
        case _:
            print("other")


if __name__ == "__main__":
    main()
