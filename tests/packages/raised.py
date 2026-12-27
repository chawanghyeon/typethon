import tinypkg


class Mine(Exception):
    pass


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


def mixed(own: bool) -> None:
    try:
        if own:
            raise Mine("from here")
        tinypkg.fail("coded")
    except (Mine, tinypkg.CodedError) as e:
        print(type(e).__name__, e, e.args[0], getattr(e, "code", "no code"))


def missing() -> None:
    try:
        tinypkg.fail("own")
    except tinypkg.TinyError as e:
        try:
            print(e.args[5])
        except IndexError as lost:
            print("lost", lost)


def main() -> None:
    print(code_of("coded"), code_of("own"), code_of("index"))
    print(as_builtin())
    mixed(True)
    mixed(False)
    missing()
    said: str = tinypkg.VERSION if code_of("index") else "none"
    print(said)
