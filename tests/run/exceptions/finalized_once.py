from typethon import own


class Failure(Exception):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name: str = name

    def __del__(self) -> None:
        print("gone", self.name)


class Guard:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        print("released", self.name)


class Guarded(Exception):
    def __init__(self, guard: own[Guard]) -> None:
        super().__init__("guarded")
        self.guard: Guard = guard


class Log:
    def __init__(self) -> None:
        self.last: Exception = ValueError("none")
        self.named: dict[str, Exception] = {}


def listed() -> None:
    errors: list[Exception] = []
    err = Failure("listed")
    print("made", err.name)
    errors.append(err)
    print("stored", len(errors), errors[0])


def in_places() -> None:
    log = Log()
    first = Failure("field")
    log.last = first
    second = Guarded(Guard("entry"))
    log.named["x"] = second
    print(log.last, len(log.named))


def returned() -> Exception:
    err = Failure("returned")
    print("made", err.name)
    return err


def caught() -> None:
    errors: list[Exception] = []
    others: list[Exception] = []
    try:
        raise Failure("caught")
    except Failure as err:
        errors.append(err)
        others.append(err)
        print("handled", err.name)
    errors.clear()
    print("cleared", len(others), others[0])
    others.clear()
    print("left caught")


def caught_with_a_guard() -> None:
    log = Log()
    try:
        raise Guarded(Guard("field"))
    except Guarded as err:
        log.last = err
        log.named["x"] = err
    log.last = ValueError("again")
    print("replaced")
    del log.named["x"]
    print("left guarded")


def raised_again() -> None:
    try:
        try:
            raise Failure("again")
        except Failure as err:
            print("first", err.name)
            raise
    except Failure as err:
        print("second", err.name)
    print("left again")


def as_a_cause() -> None:
    try:
        err = Failure("cause")
        raise RuntimeError("wrapped") from err
    except RuntimeError as outer:
        print(outer, outer.__cause__ is not None)


def as_a_context() -> None:
    try:
        try:
            raise Failure("context")
        except Failure:
            raise ValueError("next")  # noqa: B904
    except ValueError as err:
        print(err, err.__context__ is not None)
    print("left context")


def main() -> None:
    listed()
    in_places()
    print(returned())
    caught()
    caught_with_a_guard()
    raised_again()
    as_a_cause()
    as_a_context()


if __name__ == "__main__":
    main()
