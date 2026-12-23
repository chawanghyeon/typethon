from typethon import inout


def grow(xs: inout[list[list[int]]], s: list[int]) -> None:
    xs.append([1])


def main() -> None:
    xs = [[1]]
    other = [2]
    grow(xs, xs[0] if len(xs) > 0 else other)


if __name__ == "__main__":
    main()
