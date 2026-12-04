# ruff: noqa: RUF005
def label(n: int) -> tuple[int, str]:
    return (n, "n" + str(n))


def main() -> None:
    a = (1, 2)
    b = ("x", 2.5)
    c = a + b
    print(c, a, b, len(c), c[2])
    d = label(1) + label(2)
    print(d, d[3])
    e = (True,) + a + (a, "y")
    print(e, e[3])
    f = a + a
    print(f, a, f == (1, 2, 1, 2), f < a + (3, 0))
    print(len(a + a))
    pairs = [label(i) + (i * i,) for i in range(3)]
    print(pairs)


if __name__ == "__main__":
    main()
