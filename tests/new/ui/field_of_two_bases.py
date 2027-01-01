    def __init__(self) -> None:
        self.x: int = 1


class Q:
    def __init__(self) -> None:
        self.x: str = "s"


class R(P, Q):
    pass


def f(q: Q) -> str:
    return q.x


def main() -> None:
    print(f(R()))


if __name__ == "__main__":
    main()
