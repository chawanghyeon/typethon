class Base:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def name(self) -> str:
        return "base"


class Sub(Base):
    def __init__(self, n: int) -> None:
        Base.__init__(self, n)
        self.m: int = 1

    def name(self) -> str:
        return "sub " + Base.name(self)


class Err(ValueError):
    def __init__(self, n: int) -> None:
        ValueError.__init__(self, "bad", n)
        self.n: int = n


class Old:
    def __init__(self) -> None:
        super().__init__()
        self.k: int = 1


def main() -> None:
    print(Sub(1).name(), Old().k)
    try:
        raise Err(2)
    except Err as e:
        print(e, e.n)


if __name__ == "__main__":
    main()
