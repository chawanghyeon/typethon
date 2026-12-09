from dataclasses import dataclass


@dataclass
class Point:
    x: int
    y: int


def main() -> None:
    p = Point(1, 2)
    match p:
        case Point(z=1):
            print("one")
        case _:
            print("other")


if __name__ == "__main__":
    main()
