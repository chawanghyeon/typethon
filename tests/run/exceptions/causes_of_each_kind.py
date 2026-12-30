class Own(Exception):
    def __init__(self, n: int) -> None:
        super().__init__(f"own {n}")
        self.n: int = n


def a(kind: int) -> None:
    try:
        if kind == 0:
            raise Own(kind)
        raise ValueError(str(kind))
    except Own as e:
        raise KeyError(e.n) from e
    except ValueError as e:
        raise KeyError("v") from e


def d(errors: list[Exception]) -> None:
    raise TypeError("d") from errors[0]


def b(given: Exception | None) -> None:
    last: Exception | None = None
    try:
        int("x")
    except ValueError as e:
        last = e
    if given is not None:
        raise TypeError("g") from given
    raise TypeError("l") from last


def c(kind: int) -> None:
    try:
        int("q")
    except ValueError as e:
        raise TypeError("t") from (e if kind else e.__context__)


def main() -> None:
    for k in range(6):
        try:
            if k < 2:
                a(k)
            elif k < 4:
                b(OSError("o") if k == 2 else None)
            elif k == 5:
                d([ValueError("no")])
            else:
                c(k - 4)
        except (KeyError, TypeError) as e:
            print(repr(e), repr(e.__cause__), e.__suppress_context__, repr(e.__context__))


if __name__ == "__main__":
    main()
