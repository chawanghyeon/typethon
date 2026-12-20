from typing import TypeVar

W = TypeVar("X")


def same(x: W) -> W:
    return x


def main() -> None:
    print(same(1))


if __name__ == "__main__":
    main()
