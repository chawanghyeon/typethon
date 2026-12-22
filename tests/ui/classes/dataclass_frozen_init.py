from dataclasses import dataclass


@dataclass(frozen=True)
class Point:
    x: int

    def __init__(self, x: int) -> None:
        self.x = x


def main() -> None:
    print(Point(1))


if __name__ == "__main__":
    main()
