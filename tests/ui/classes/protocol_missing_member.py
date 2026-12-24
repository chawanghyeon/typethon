from typing import Protocol


class Counter(Protocol):
    def bump(self) -> int: ...


def read(c: Counter) -> int:
    return c.total


def main() -> None:
    print("none")


if __name__ == "__main__":
    main()
