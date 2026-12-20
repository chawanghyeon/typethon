from typing import TypeVar

T = TypeVar("T")
U = TypeVar("U", covariant=True)
T = TypeVar("T")


def main() -> None:
    pass


if __name__ == "__main__":
    main()
