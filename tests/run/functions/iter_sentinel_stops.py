from collections.abc import Iterator


def until_nine(xs: list[int]) -> Iterator[int]:
    it = iter(xs)
    for x in iter(lambda: next(it), 9):
        yield x * 2


def main() -> None:
    numbers = iter([3, 4, 5])
    for x in iter(lambda: next(numbers), 0):
        print(x)
    else:  # noqa: PLW0120
        print("no more")
    print(list(until_nine([1, 9, 2])))
    print(list(until_nine([1, 2])))
    words = iter(["a", "b"])
    for word in iter(lambda: next(words), "b"):
        print(word)
    else:  # noqa: PLW0120
        print("b came")
    try:
        for x in iter(lambda: next(numbers) // 2, 0):
            print(x)
        print("ended without a number")
        for x in iter(lambda: 1 // len([0][:0]), 0):
            print(x)
    except ZeroDivisionError as e:
        print(type(e).__name__)


if __name__ == "__main__":
    main()
