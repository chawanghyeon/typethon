def whole() -> None:
    try:
        raise ExceptionGroup("all", [ValueError("a"), TypeError("b")])
    except* Exception as eg:
        eg.add_note("seen whole")
        raise


def part() -> None:
    try:
        raise ExceptionGroup("some", [ValueError("a"), TypeError("b")])
    except* ValueError as eg:
        eg.add_note("seen part")
        raise


def both_parts() -> None:
    try:
        raise ExceptionGroup("two", [ValueError("a"), TypeError("b"), KeyError("c")])
    except* ValueError as eg:
        eg.add_note("first")
        raise
    except* TypeError as eg:
        eg.add_note("second")
        raise KeyError("new")  # noqa: B904


def noted_before() -> None:
    try:
        try:
            raise ExceptionGroup("outer", [ValueError("a"), TypeError("b")])
        except ExceptionGroup as eg:
            eg.add_note("before")
            raise
    except* ValueError:
        raise


def main() -> None:
    try:
        whole()
    except ExceptionGroup as eg:
        print(repr(eg), eg.__notes__)
    try:
        part()
    except ExceptionGroup as eg:
        print(repr(eg))
        for e in eg.exceptions:
            print(repr(e))
    try:
        both_parts()
    except ExceptionGroup as eg:
        print(repr(eg))
    try:
        noted_before()
    except ExceptionGroup as eg:
        print(repr(eg), eg.__notes__)


if __name__ == "__main__":
    main()
