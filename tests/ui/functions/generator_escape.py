from collections.abc import Iterator


def countdown(n: int) -> Iterator[int]:
    while n > 0:
        yield n
        n -= 1


def stored() -> None:
    held = [countdown(1)]
    print(len(held))


def moved() -> None:
    it = countdown(2)
    print(next(it))
    other = it
    print(next(other))


def printed() -> None:
    print(countdown(3))


def paired() -> None:
    pair = (countdown(1), 1)
    print(pair[1])


def chosen(flag: bool) -> None:
    it = countdown(1) if flag else countdown(2)
    print(next(it, 0))


def main() -> None:
    stored()
    moved()
    printed()
    paired()
    chosen(True)


if __name__ == "__main__":
    main()
