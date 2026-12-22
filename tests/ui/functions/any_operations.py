from typing import Any


def add(x: Any) -> int:
    return x + 1


def first(xs: Any) -> int:
    for item in xs:
        return 1
    return 0


def main() -> None:
    print(add(1), first([1]))


if __name__ == "__main__":
    main()
