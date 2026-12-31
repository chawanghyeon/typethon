class Broken(ValueError):
    def __init__(self, code: int) -> None:
        super().__init__(f"code {code}")
        self.code: int = code


def fail(d: dict[str, int], key: str) -> int:
    try:
        return d[key]
    except KeyError as e:
        raise Broken(3) from e


def implicit(d: dict[str, int]) -> int:
    try:
        return d["x"]
    except KeyError:
        return int("zz")


def main() -> None:
    try:
        fail({}, "k")
    except Broken as e:
        print(repr(e), e.args, e.code, repr(e.__cause__), e.__suppress_context__, repr(e.__context__))
        if e.__cause__ is not None:
            print(type(e.__cause__).__name__, e.__cause__)
    try:
        implicit({})
    except ValueError as e:
        print(e, repr(e.__context__), e.__cause__ is None)
    try:
        raise ValueError(1, "a")
    except ValueError as e:
        print(e.args, e, repr(e))
    try:
        raise ValueError((1,))
    except ValueError as e:
        print(e.args, e, repr(e))
        e.add_note("one")
        e.add_note("two")
        print(e.__notes__)
    try:
        raise SystemExit(4)
    except SystemExit as e:
        print(e.code, repr(e))


if __name__ == "__main__":
    main()
