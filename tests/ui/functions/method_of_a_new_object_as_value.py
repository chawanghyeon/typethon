from collections.abc import Callable


class Tally:
    def __init__(self, step: int) -> None:
        self.step: int = step

    def add(self, n: int) -> int:
        return n * self.step


def main() -> None:
    first: Callable[[int], int] = Tally(2).add
    print(first(1))


if __name__ == "__main__":
    main()
