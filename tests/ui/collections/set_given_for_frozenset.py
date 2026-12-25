def total(items: frozenset[int]) -> int:
    return sum(items)


def main() -> None:
    print(total({1, 2}))


if __name__ == "__main__":
    main()
