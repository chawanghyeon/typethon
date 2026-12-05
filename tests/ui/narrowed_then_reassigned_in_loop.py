def maybe(n: int) -> int | None:
    if n > 2:
        return None
    return n


def main() -> None:
    x = maybe(0)
    if x is not None:
        for i in range(5):
            print(x + 1)
            x = maybe(i)


if __name__ == "__main__":
    main()
