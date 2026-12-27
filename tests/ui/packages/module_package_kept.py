import tinypkg


def keep() -> None:
    b = tinypkg.box(1)
    print(b)


def held() -> None:
    xs = [tinypkg.box(1)]
    print(xs)


def given(conn: tinypkg.Box) -> None:
    print(1)


def back() -> tinypkg.Box:
    return tinypkg.box(1)


def text() -> str:
    return tinypkg.box(1).total()


def half(a) -> float:
    return a.total() / 2


def uses() -> None:
    print(half(tinypkg.box(4)))


def loop() -> None:
    for r in tinypkg.rows():
        print(r)
    print([r for r in tinypkg.rows()])


def entered() -> None:
    with tinypkg.guard("a") as g:
        print(g)


class Holder:
    def __init__(self) -> None:
        self.b = tinypkg.box(1)


def star(xs: list[int]) -> None:
    tinypkg.names(*xs)


def named(d: dict[str, int]) -> None:
    tinypkg.names(**d)


def numbers() -> None:
    n: int = 2
    n = tinypkg.box(n).total() + "a"
    print(n)
    print(tinypkg.nothing() is None, tinypkg.box(1) if n else tinypkg.box(2))


def branches(n: int) -> None:
    print(tinypkg.box(1) if n else "none", tinypkg.box(1) if n else None)
    text: str = tinypkg.VERSION if n else "none"
    print(text)


def caught() -> None:
    try:
        tinypkg.fail("coded")
    except tinypkg.CodedError as e:
        code = e.code
        print(code)
