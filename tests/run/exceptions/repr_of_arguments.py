class Two(Exception):
    def __init__(self, n: int, why: str) -> None:
        super().__init__(n, why)
        self.n: int = n


class One(ValueError):
    def __init__(self, n: int) -> None:
        super().__init__(n)
        self.n: int = n


class Under(One):
    def __init__(self, n: int) -> None:
        super().__init__(n + 1)


class Text(KeyError):
    def __init__(self, why: str) -> None:
        super().__init__(why)
        self.why: str = why


class Gone(KeyError):
    def hint(self) -> str:
        return "look " + super().__str__()


class Lost(Gone):
    def __init__(self, n: int) -> None:
        super().__init__(f"n{abs(n)}")


class Bare(Exception):
    def __init__(self, n: int) -> None:
        super().__init__()
        self.n: int = n


class Silent(Exception):
    def __init__(self, n: int, name: str) -> None:
        self.n: int = n


class Items(Exception):
    def __init__(self, xs: list[int]) -> None:
        super().__init__(xs)


class Plain(LookupError):
    pass


def fail(k: int) -> None:
    if k == 0:
        raise Two(1, "q")
    if k == 1:
        raise One(5)
    if k == 2:
        raise Text("it's")
    if k == 3:
        raise Bare(4)
    if k == 4:
        raise Silent(3, "s")
    raise Items([1, 2])


def fail_later(k: int) -> None:
    if k == 6:
        raise Under(6)
    if k == 7:
        raise Gone("g'")
    if k == 8:
        raise Gone(f"g{k}")
    if k == 9:
        raise Lost(4)
    if k == 10:
        raise Gone
    raise Plain("p")


def main() -> None:
    for k in range(12):
        try:
            if k < 6:
                fail(k)
            fail_later(k)
        except Gone as e:
            print(f"{e!r} | {e} | {e.hint()} | {e.args}")
        except Exception as e:
            print(f"{e!r} | {e}")
    kept = [One(3), One(4)]
    print(kept, repr(Two(2, "x")))


if __name__ == "__main__":
    main()
