def size(x: int | str | list[str] | None) -> int:
    if x is None or (isinstance(x, (str, list)) and len(x) == 0):
        return 0
    return x if isinstance(x, int) else len(x)


def number(x: int | str) -> int:
    return int(x) + 1


def real(x: int | str | float) -> float:
    return float(x)


def main() -> None:
    print(size(3), size("abc"), size(["a"]), size(None), size(""), size([]))
    print(number("4"), number(5), real("2.5"), real(3), real(1.5))


if __name__ == "__main__":
    main()
