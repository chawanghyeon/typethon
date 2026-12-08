from typethon import inout


def shrink(xs: inout[list[list[int]]]) -> int:
    del xs[0]
    return 0


def main() -> None:
    xs = [[1, 2], [3]]
    print(xs[0][shrink(xs)])


if __name__ == "__main__":
    main()
