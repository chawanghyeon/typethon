from collections.abc import Iterator


def countdown(n: int) -> Iterator[int]:
    while n > 0:
        yield n
        n -= 1


def main() -> None:
    xs = [1, 2, 3, 4]
    it: Iterator[int] = iter(xs)
    print(next(it), list(it))
    doubled: Iterator[int] = (x * 2 for x in xs if x > 1)
    print(next(doubled), sum(doubled))
    left: Iterator[int] = countdown(3)
    print(next(left))


if __name__ == "__main__":
    main()
