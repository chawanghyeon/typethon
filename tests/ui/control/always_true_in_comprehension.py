def kept(xs: list[int], ys: list[int]) -> list[int]:
    first = [x for x in xs if x is not None]
    second = [x for x in xs if x > 1 if x is not None and x < 9]
    third = {x: y for x, y in zip(xs, ys, strict=True) if isinstance(x, int) if y is not None}
    return first + second + list(third)


def main() -> None:
    print(kept([1, 2, 3], [4, 5, 6]))


if __name__ == "__main__":
    main()
