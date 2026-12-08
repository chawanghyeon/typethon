from dataclasses import dataclass


@dataclass
class Box:
    width: int

    def __init__(self, width: int) -> None:
        self.width = width
        self.area = width * width


def main() -> None:
    print(Box(3))


if __name__ == "__main__":
    main()
