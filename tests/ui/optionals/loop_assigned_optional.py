def next_one(n: int) -> int | None:
    if n > 2:
        return n
    return None


def settle(start: int) -> int:
    n = start
    x = next_one(n)
    while x is None:
        n += 1
        x = next_one(n)
        if n > 100:
            break
    return x + 1


def main() -> None:
    print(settle(0))


if __name__ == "__main__":
    main()
