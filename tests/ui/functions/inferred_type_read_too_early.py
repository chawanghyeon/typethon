from enum import Enum


class Lamp:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def paint(self, color) -> str:
        return f"{self.name} is {color.name.lower()}"

    class Color(Enum):
        RED = 1
        BLUE = 2


def main() -> None:
    lamp = Lamp("desk")
    print(lamp.paint(Lamp.Color.RED))
    print(lamp.paint(Lamp.Color.BLUE))


if __name__ == "__main__":
    main()
