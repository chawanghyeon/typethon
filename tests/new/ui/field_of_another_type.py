from dataclasses import dataclass


@dataclass
class A:
    x: int = 1


@dataclass
class B(A):
    x: str = "s"  # type: ignore


class P:
    def __init__(self) -> None:
        self.x: int = 1


class Q(P):
    def __init__(self) -> None:
        super().__init__()
        self.x: str = "s"


def f(q: P) -> int:
    return q.x


def g(q: A) -> int:
    return q.x


def main() -> None:
    print(f(Q()), g(B()))


if __name__ == "__main__":
    main()
