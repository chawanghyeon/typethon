import tinypkg
from tinypkg import guard, vec


class _Mine(Exception):
    def __init__(self, n: int) -> None:
        super().__init__(f"mine {n}")
        self.n: int = n


def code_of(kind: str) -> int:
    try:
        tinypkg.fail(kind)
    except tinypkg.CodedError as e:
        text: str = e.message
        n: int = e.code
        print(text, n, e.where.plus(1), e.shown(), e.shown(mark="?"), type(e).__name__, e)
        if e.code == 7:
            print("seven", e.args, repr(e))
        return n
    except tinypkg.TinyError as e:
        parts: tuple[str, int] | None = None
        if len(e.args) == 2:
            parts = (str(e.args[0]), int(e.args[1]))
        print(parts, type(e).__name__, isinstance(e, tinypkg.IndexTiny), hasattr(e, "code"))
        return -1
    return 0


def as_builtin() -> str:
    try:
        tinypkg.fail("index")
    except IndexError as e:
        return f"{type(e).__name__}: {e}"
    return "none"


def missing() -> None:
    try:
        tinypkg.fail("own")
    except tinypkg.TinyError as e:
        try:
            print(e.args[5])
        except IndexError as lost:
            print("lost", lost)


def plain() -> None:
    with guard("a"), guard("b"):
        print("in")
    with guard("c", tinypkg.TinyError):
        tinypkg.fail("own")
    print("went on")
    for i in range(3):
        with guard(f"loop{i}"):
            if i == 1:
                continue
            print("body", i)
            if i == 2:
                break


def gives(x: int) -> int:
    with guard("r"):
        if x == 2:
            tinypkg.fail("index")
        return x + 1


def hidden() -> int:
    with guard("h", tinypkg.TinyError):
        tinypkg.fail("own")
        return 1
    return 2


def builtin() -> None:
    xs: list[int] = list(tinypkg.squares(4))
    xs.append(1)
    n: int = sum(tinypkg.squares(4))
    print(xs, n, len(vec(1, 2, 3)) + 1, sorted(tinypkg.names("b", "a")), max(vec(3, 9)))
    print(isinstance(vec(1), tinypkg.Vec), isinstance(3, tinypkg.Vec), hasattr(tinypkg, "nope"))
    if any(vec(0, 1)) and len(vec()) == 0:
        print("any")
    d: dict[str, int] = dict(tinypkg.table())
    print(d, next(tinypkg.squares(2)), next(iter(vec(1))), tuple(tinypkg.squares(2)))
    print(", ".join(str(x) for x in xs), abs(vec(-3)[0]), getattr(tinypkg, "NOPE", 3))


def stores() -> None:
    box = tinypkg.box(3)
    box.n = 8
    box.n += 2
    print(box, box.total())
    table = tinypkg.table()
    table["z"] = [1, 2]
    table["a"] += 5
    del table["b"]
    table["z"][0] = "first"
    print(table)
    print(vec(1, 2, 3, 4)[1:3], vec(5, 6, 7)[0, 2])


def raises(kind: int) -> None:
    if kind == 0:
        raise tinypkg.CodedError("too much", 4)
    if kind == 1:
        raise tinypkg.TinyError
    if kind == 2:
        try:
            raise KeyError("first")
        except KeyError as e:
            raise tinypkg.CodedError("linked", 5) from e
    if kind == 3:
        raise tinypkg.box(1)
    if kind == 4:
        raise KeyError("plain")
    try:
        tinypkg.fail("coded")
    except (_Mine, tinypkg.CodedError) as e:
        print("again", e)
        raise


def main() -> None:
    print(code_of("coded"), code_of("own"), code_of("index"))
    print(as_builtin())
    missing()
    said: str = tinypkg.VERSION if code_of("index") else "none"
    print(said, tinypkg.nothing() or "other")
    plain()
    print(gives(3))
    try:
        gives(2)
    except (_Mine, IndexError) as e:
        print("got", e)
    print(hidden())
    builtin()
    stores()


def tested() -> str:
    box = tinypkg.box(0)
    told = ""
    if box.n == 7:
        told += "a"
    if box.n == 0:
        told += "b"
    while box.n != 0:
        told += "c"
        break
    told += "d" if box.n > 3 else "e"
    told += "f" if not (box.n < 3) else "g"
    assert box.n <= 0
    return told + str(len([1 for _ in range(3) if box.n == 1]))
