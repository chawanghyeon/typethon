from collections.abc import Iterator

from typethon import own


def watch(xs: list[int]) -> Iterator[int]:
    try:
        for x in xs:
            yield x
    finally:
        print("left", xs)


def keep(xs: own[list[int]]) -> int:
    return len(xs)


def rebound() -> None:
    xs = [1, 2, 3]
    it = watch(xs)
    print(next(it))
    xs = [4]
    print(xs)


def moved() -> None:
    xs = [1, 2, 3]
    it = watch(xs)
    print(next(it))
    print(keep(xs))


def main() -> None:
    rebound()
    moved()


if __name__ == "__main__":
    main()
