from typing import TypeVar

N = TypeVar("N", bound=int)


def count(n: N) -> N:
    return n


def main() -> None:
    print(count(1))


if __name__ == "__main__":
    main()
