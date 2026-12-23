from typing import Self

from typethon import inout


class Failure(ValueError):
    pass


class Log:
    def __init__(self) -> None:
        self.items: list[Exception] = []
        self.last: Exception | None = None

    def add(self: inout[Self], err: Exception) -> None:
        self.items.append(err)
        self.last = err


def parse(text: str) -> int:
    try:
        return int(text)
    except ValueError as err:
        raise Failure("bad " + text) from err


def failures(items: list[str]) -> list[Exception]:
    found: list[Exception] = []
    for item in items:
        try:
            parse(item)
        except Failure as err:
            found.append(err)
    return found


def first_error(items: list[str]) -> Exception | None:
    last: Exception | None = None
    for item in items:
        try:
            parse(item)
        except ValueError as err:
            last = err
    return last


def made() -> Exception:
    return KeyError("missing")


def main() -> None:
    found = failures(["1", "x", "", "7"])
    print(len(found))
    for e in found:
        print(type(e).__name__, e, isinstance(e, ValueError), isinstance(e, KeyError))
        print(repr(e), e.args[0])
        cause = e.__cause__
        if cause is not None:
            print("cause", type(cause).__name__, cause, e.__suppress_context__)
    last = first_error(["1", "2"])
    print(last is None)
    last = first_error(["q"])
    if last is not None:
        print("last", last)
    key = made()
    print(repr(key), str(key), key.args)
    try:
        raise key
    except KeyError as again:
        print("again", again)
    err = ValueError("made")
    print(err, repr(err), len(err.args))
    try:
        raise err
    except Exception as caught:
        print(type(caught).__name__, caught)
    log = Log()
    for text in ["a", "2", "b"]:
        try:
            parse(text)
        except Failure as bad:
            log.add(bad)
    print(len(log.items), log.last is not None)
    for item in log.items:
        print(item)
    print(Exception(), repr(Exception()), repr(IndexError("out")))


if __name__ == "__main__":
    main()
