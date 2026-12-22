from enum import Enum, unique


@unique
class Color(Enum):
    RED = 1
    GREEN = 2


def main() -> None:
    print(Color.RED, Color(2), Color.GREEN.value)


if __name__ == "__main__":
    main()
