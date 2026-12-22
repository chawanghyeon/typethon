def total(items: frozenset[int]) -> int:
    return sum(items)


def main() -> None:
    a: frozenset[int] = {1, 2}
    b: set[int] = frozenset({1, 2})
    print(total({1, 2}), a, b)


if __name__ == "__main__":
    main()
