def whole(n: int | None) -> int:
    return -1 if n is None else n


def number(n: int | float) -> float:
    return float(n) * 2.0


def a(x: int | str | None) -> int:
    if isinstance(x, str):
        return len(x)
    return whole(x)


def b(x: int | str | float) -> float:
    if isinstance(x, str):
        return 0.0
    y = number(x)
    return y


def c(x: int | str | None) -> int | None:
    if isinstance(x, str):
        return 7
    return x


def d(x: int | str | None) -> int:
    return 9 if isinstance(x, str) else whole(x)


def main() -> None:
    print(a("abc"), a(4), a(None), b("x"), b(2), b(1.5), c("s"), c(None), c(3), d("x"), d(None), d(1))


if __name__ == "__main__":
    main()
