from collections.abc import Iterator


def evens(n: int) -> Iterator[int]:
    for i in range(0, n, 2):
        yield i


def first(n: int) -> Iterator[int]:
    print("first", n)
    return evens(n)


def listed(names: list[str]) -> Iterator[str]:
    return iter(sorted(names))


def main() -> None:
    print(list(first(5)), list(listed(["b", "a"])))


if __name__ == "__main__":
    main()
