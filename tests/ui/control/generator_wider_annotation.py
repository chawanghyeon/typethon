from collections.abc import Iterable


def evens(n: int) -> Iterable[int]:
    for i in range(n):
        yield i * 2


def main() -> None:
    print(list(evens(3)))


if __name__ == "__main__":
    main()
