from enum import Enum, auto


class Tag(str, Enum):
    A = auto()


def main() -> None:
    print(Tag.A)


if __name__ == "__main__":
    main()
