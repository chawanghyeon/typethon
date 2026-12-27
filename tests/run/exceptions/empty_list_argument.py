from typethon import own


class Invalid(Exception):
    def __init__(self, fields: own[list[str]], note: str | None = None) -> None:
        self.fields: list[str] = fields
        self.note: str = note or "-"


class Counted(ValueError):
    def __init__(self, counts: own[dict[str, int]]) -> None:
        super().__init__({}, [1, "a", (2.0,)])
        self.counts: dict[str, int] = counts


class Plain(Exception):
    def note(self) -> str:
        return f"noted {self}"


def check(kind: int) -> None:
    if kind == 0:
        raise Invalid([])
    if kind == 1:
        raise Invalid([], None)
    if kind == 2:
        raise Invalid(list(), note="made")
    if kind == 3:
        raise Counted({})
    if kind == 4:
        raise Plain([])
    if kind == 5:
        raise Plain({}, "x", [[], [1]])
    if kind == 6:
        raise Invalid(["a", "b"], note="both")
    raise Plain(None)


def main() -> None:
    for kind in range(8):
        try:
            check(kind)
        except Invalid as e:
            print(e, repr(e), len(e.fields), e.note)
        except Counted as e:
            print(e, repr(e), len(e.counts))
        except Plain as e:
            print(e, repr(e), e.note())


if __name__ == "__main__":
    main()
