from dataclasses import dataclass


@dataclass
class Point:
    x: int
    y: int


def main() -> None:
    p = Point(1, 2)
    match p:
        case Point(x=0):
            print("on the y axis")
        case _:
            print("elsewhere")


if __name__ == "__main__":
    main()

