from collections.abc import Iterator

SEEN: list[int] = [1, 2, 3]


def reads() -> Iterator[int]:
    for x in SEEN:
        yield x


def grows() -> Iterator[int]:
    global SEEN
    SEEN.append(9)
    yield 1
    SEEN.append(10)


def main() -> None:
    a = reads()
    b = grows()
    print(next(a), next(b), next(a))


if __name__ == "__main__":
    main()
