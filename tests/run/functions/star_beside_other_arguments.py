from datetime import timedelta


def pair(n: int) -> tuple[int, str]:
    return n, "a"


def f(a: int, b: str, c: bool, d: float = 1.0) -> str:
    return f"{a} {b} {c} {d}"


def g(a: int, b: str) -> str:
    return b * a


class P:
    def __init__(self, a: int, b: str, c: bool) -> None:
        self.a: int = a
        self.b: str = b
        self.c: bool = c

    def m(self, z: str, a: int, b: str, *, k: int = 0) -> str:
        return f"{z}{a}{b}{k}{self.a}"


def main() -> None:
    print(f(*pair(3), False))
    print(f(*pair(3), c=True))
    q = pair(2)
    print(f(*q, True, 2.5), g(*q))
    p = P(*pair(3), True)
    print(p.m("z", *q, k=3), p.b)
    print(timedelta(1, 2), max(q[0], 4))


if __name__ == "__main__":
    main()
