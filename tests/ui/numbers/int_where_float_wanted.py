def rate(a: int, b: int) -> float:
    if b == 0:
        return 0
    return a / b


def pick(xs: list[float]) -> float:
    return xs[0] if xs else 0


def show(x: float) -> None:
    print(x)


def main() -> None:
    n = 3
    show(5)
    show(n)
    print(rate(1, 2), pick([]))
    y: float = 0
    y += 1
    print(f"{y} {max(0, y):.1f} {min(n, y):.1f} {max(y, 100):.1f}")
    xs = [1, 2.5]
    d = {"a": 0, "b": 1.5}
    r = 0 if n else 1.5
    print(xs, d, r, sum(xs), n * 1.5 or 0)
    zs: list[float] = [1, 2]
    zs.append(3)
    print(zs)


if __name__ == "__main__":
    main()
