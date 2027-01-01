from enum import Enum

Pair = tuple[Late, int]


class Lamp:
    def paint(self, color: Color) -> str:
        return color.name

    class Color(Enum):
        RED = 1


class Late:
    x: int = 1


def main() -> None:
    print(Lamp().paint(Lamp.Color.RED))


if __name__ == "__main__":
    main()
