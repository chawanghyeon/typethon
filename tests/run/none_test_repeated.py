def f(x: int | None) -> int:
    if x is not None:
        if x is not None:
            return x + 1
        return -1
    return 0 if x is None else 5


def main() -> None:
    print(f(1), f(None))


if __name__ == "__main__":
    main()
