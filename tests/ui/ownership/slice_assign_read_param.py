from typethon import inout


def clear(xs: list[int]) -> None:
    del xs[1:]
    xs[:1] = [0]


def main() -> None:
    xs = [1, 2, 3]
    clear(xs)
    print(xs)


if __name__ == "__main__":
    main()
