from typethon import inout


def grow(xs: inout[list[int]]) -> None:
    xs.append(1)


def chosen(first: bool) -> None:
    xs, ys = [1], [2]
    grow(xs if first else ys)
    print(xs, ys)


def sorted_away() -> None:
    [3, 1].sort()


def main() -> None:
    chosen(True)
    sorted_away()


if __name__ == "__main__":
    main()
