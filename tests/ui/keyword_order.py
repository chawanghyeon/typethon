def g(n: int) -> int:
    print(n)
    return n


def f(a: int, b: int) -> None:
    print(a, b)


def main() -> None:
    f(b=g(1), a=g(2))
