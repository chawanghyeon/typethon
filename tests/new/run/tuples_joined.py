HEAD = ("a", "b")


def more(xs: tuple[str, ...], n: int) -> tuple[str, ...]:
    return ("x",) + xs + HEAD + ("-",) * n


def main() -> None:
    xs: list[int | str] = [1] * 2 + ["a"]
    ys = [1, 2] + [3]
    print(more(("q",), 2), xs, ys, ("z",) * 3, ("a", 1) + ("b",))
    row: tuple[int, ...] = (0,) * len(ys)
    print(row, sum(row + (4,)))
    rest = tuple(ys)
    print((0,) + rest, rest + (9,), (0,) + rest == (0, 1, 2, 3))


if __name__ == "__main__":
    main()
