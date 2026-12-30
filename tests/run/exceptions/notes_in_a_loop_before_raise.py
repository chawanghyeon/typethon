class Bad(ValueError):
    pass


class Worse(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"code {code}")
        self.code: int = code


def check(names: list[str], deep: bool) -> None:
    e = Bad("names")
    e.add_note("first")
    for i, n in enumerate(names):
        if n.startswith("x"):
            e.add_note(f"{i}: {n}")
        elif deep:
            for c in n:
                e.add_note(c)
    if deep:
        e.add_note("deep")
    else:
        e.add_note("shallow")
    raise e


def coded(code: int, cause: Exception | None) -> int:
    err = Worse(code)
    if code > 3:
        err.add_note(f"over by {code - 3} for {err.code}")
    raise err from cause


def two(n: int) -> None:
    if n:
        a = Bad("a")
        while n > 0:
            a.add_note(str(n))
            n -= 1
        raise a
    b = Bad("b")
    try:
        b.add_note(str(int("q")))
    except ValueError as x:
        b.add_note(str(x))
    raise b


def main() -> None:
    for names, deep in ((["xa", "bc"], True), (["b"], False)):
        try:
            check(names, deep)
        except Bad as e:
            print(e, e.__notes__)
    for code in (1, 5, 9):
        try:
            print(coded(code, KeyError("k") if code == 5 else None))
        except Worse as e:
            print(e.code, e, getattr(e, "__notes__", []), repr(e.__cause__))
    for n in (2, 0):
        try:
            two(n)
        except Bad as e:
            print(e, e.__notes__)


if __name__ == "__main__":
    main()
