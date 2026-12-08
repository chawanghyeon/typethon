def pick(a: int | None, b: int | None) -> int:
    if a is not None or b is not None:
        return b + 1
    return 0


def main() -> None:
    print(pick(1, None))


if __name__ == "__main__":
    main()
