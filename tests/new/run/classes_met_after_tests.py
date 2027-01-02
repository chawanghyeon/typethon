class A:
    def __init__(self) -> None:
        self.n: int = 1


class B(A):
    pass


class C(A):
    pass


class D(C):
    pass


def made(at: int) -> A | None:
    return B() if at == 1 else C() if at == 2 else D() if at == 3 else A()


def both(at: int) -> list[A]:
    error = made(at)
    if isinstance(error, B):
        print("b")
    elif isinstance(error, C):
        print("c")
    else:
        return []
    return [error]


def either(at: int) -> list[A]:
    error = made(at)
    if isinstance(error, (B, C)):
        return [error]
    return []


def plain(error: A) -> int:
    if isinstance(error, B):
        print("b")
    elif isinstance(error, C):
        print("c")
    else:
        return 0
    return error.n


def returned(at: int) -> A:
    error = made(at)
    while error is None:
        error = made(0)
    if isinstance(error, B):
        error.n = 7
    return error


def main() -> None:
    print([returned(at).n for at in range(4)])
    for at in range(4):
        print(len(both(at)), len(either(at)), sum(a.n for a in both(at)), plain(A()), plain(B()), plain(D()))


if __name__ == "__main__":
    main()
