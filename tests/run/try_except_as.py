class ParseError(ValueError):
    pass


def parse(s: str) -> int:
    if s == "":
        raise ParseError("empty")
    if s == "?":
        raise ParseError
    return int(s)


def key_errors() -> None:
    table = {"a": 1}
    for k in ["b", "it's"]:
        try:
            print(table[k])
        except KeyError as e:
            print("missing", e, str(e), f"[{e}]", f"{e!s}")
    nums = {1: 2}
    try:
        print(nums[7])
    except LookupError as e:
        print("lookup", e)
    flags = {True: 1}
    try:
        print(flags[False])
    except KeyError as e:
        print("flag", e)


def messages() -> None:
    for s in ["12", "", "?", "x"]:
        try:
            print(parse(s))
        except ParseError as e:
            print("parse error:", e, len(str(e)))
        except ValueError as err:
            print("value error:", err)


def rethrow(s: str) -> int:
    try:
        return parse(s)
    except ValueError:
        print("logging", s)
        raise


def rethrow_named(s: str) -> int:
    try:
        return parse(s)
    except ParseError as e:
        try:
            return [1][5]
        except IndexError:
            print("inner caught")
        raise e


def nested_bare(xs: list[int]) -> int:
    try:
        return xs[3]
    except IndexError:
        try:
            return 10 // xs[0]
        except ZeroDivisionError as z:
            print("zero:", z)
        raise


def main() -> None:
    key_errors()
    messages()
    try:
        rethrow("")
    except ParseError as e:
        print("outer", e)
    try:
        rethrow_named("?")
    except ValueError as e:
        print("outer named", e, str(e) == "")
    try:
        nested_bare([0])
    except IndexError as e:
        print("outer index", e)
    for i in range(3):
        try:
            print(10 // (i - 1))
        except ZeroDivisionError as e:
            print(f"step {i}: {e}")


if __name__ == "__main__":
    main()
