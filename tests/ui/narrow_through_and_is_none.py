def add(a: int | None, b: int | None) -> int:
    if a is None and b is None:
        return 0
    return a + 1


def main() -> None:
    print(add(1, None))


if __name__ == "__main__":
    main()
