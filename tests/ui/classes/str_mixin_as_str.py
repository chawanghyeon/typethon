from enum import Enum


class Tag(str, Enum):
    A = "a"


def shown(s: str) -> str:
    return f"{s}"


def main() -> None:
    print(shown(Tag.A))


if __name__ == "__main__":
    main()
