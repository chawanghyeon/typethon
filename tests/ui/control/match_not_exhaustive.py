from enum import Enum


class Color(Enum):
    RED = 1
    GREEN = 2
    BLUE = 3


def name(c: Color) -> str:
    match c:
        case Color.RED:
            return "red"
        case Color.GREEN:
            return "green"


def main() -> None:
    print(name(Color.RED))


if __name__ == "__main__":
    main()

