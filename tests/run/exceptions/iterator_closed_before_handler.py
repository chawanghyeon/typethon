from collections.abc import Iterator


def watch(xs: list[int]) -> Iterator[int]:
    try:
        yield from xs
    finally:
        print("left", xs)


def raised() -> None:
    xs = [8, 9]
    it = watch(xs)
    print(next(it))
    raise ValueError("stop")


def main() -> None:
    try:
        raised()
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
