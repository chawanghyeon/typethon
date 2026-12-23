class Rejected(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"rejected {code}")
        self.code: int = code


class Plain(Exception):
    pass


def check(n: int) -> None:
    if n < 0:
        raise Rejected(n)
    if n == 0:
        raise ValueError("zero")
    if n == 1:
        raise Plain("one")


def widen(err: Rejected) -> Exception:
    return err


def keep(n: int) -> Exception | None:
    try:
        check(n)
    except Rejected as e:
        print("rejected", e.code)
        return widen(e)
    except Exception as e:
        return e
    return None


def main() -> None:
    errors: list[Exception] = []
    for n in range(-1, 3):
        err = keep(n)
        if err is not None:
            errors.append(err)
    for e in errors:
        print(type(e).__name__, e, isinstance(e, Plain), isinstance(e, Exception), isinstance(e, ValueError))
    mixed: list[Exception] = [ValueError("a"), Rejected(3), Plain("b")]
    for m in mixed:
        print(repr(m))
    try:
        raise mixed[1]
    except Rejected as again:
        print("again", again.code)


if __name__ == "__main__":
    main()
