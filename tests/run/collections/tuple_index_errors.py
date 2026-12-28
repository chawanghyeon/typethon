def nth(xs: tuple[int, ...], i: int) -> int:
    return xs[i]


def tried(rows: tuple[tuple[str, ...], ...], names: list[str], i: int) -> None:
    try:
        print(rows[i][i])
    except IndexError as e:
        print(e)
    try:
        print(names[i])
    except IndexError as e:
        print(e)


def main() -> None:
    xs = tuple(range(3))
    for i in (2, 3, -3, -4):
        try:
            print(nth(xs, i))
        except IndexError as e:
            print(e)
    tried((("a", "b"), ("c",)), ["a", "b"], 0)
    tried((("a", "b"), ("c",)), ["a", "b"], 1)
    tried((("a", "b"), ("c",)), ["a", "b"], 2)
    print(xs.index(2))
    try:
        print(xs.index(7))
    except ValueError as e:
        print(e)
    try:
        print(xs.index(2, 0, 2))
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
