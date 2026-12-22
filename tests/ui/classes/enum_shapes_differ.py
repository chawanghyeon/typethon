from enum import Enum


class Size(Enum):
    SMALL = (1, 2.5)
    LARGE = (2, 3)


def main() -> None:
    print(Size.SMALL)


if __name__ == "__main__":
    main()
