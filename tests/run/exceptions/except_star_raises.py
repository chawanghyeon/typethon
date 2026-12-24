from collections.abc import Callable


class Retry(Exception):
    pass


def both() -> None:
    raise ExceptionGroup("both", [ValueError("v"), TypeError("t")])


def tree(e: Exception, depth: int) -> None:
    print("  " * depth + type(e).__name__, e)
    if isinstance(e, ExceptionGroup):
        for part in e.exceptions:
            tree(part, depth + 1)


def raised_beside_the_rest() -> None:
    try:
        both()
    except* ValueError:
        raise KeyError("new")  # noqa: B904


def raised_twice() -> None:
    try:
        both()
    except* ValueError:
        raise KeyError("first")  # noqa: B904
    except* TypeError:
        raise RuntimeError("second")  # noqa: B904


def raised_alone() -> None:
    try:
        both()
    except* (ValueError, TypeError):
        raise Retry("again")  # noqa: B904


def raised_again() -> None:
    try:
        both()
    except* ValueError:
        print("seen")
        raise


def raised_by_name() -> None:
    try:
        both()
    except* ValueError as eg:
        raise eg


def raised_from() -> None:
    try:
        raise ExceptionGroup("one", [ValueError("v")])
    except* ValueError as eg:
        raise Retry("from") from eg


def report(f: Callable[[], None]) -> None:
    try:
        f()
    except Exception as e:
        tree(e, 0)


def links(f: Callable[[], None]) -> None:
    try:
        f()
    except Exception as e:
        cause, context = e.__cause__, e.__context__
        if cause is not None:
            print("cause", type(cause).__name__, cause)
        if context is not None:
            print("context", type(context).__name__, context)


def main() -> None:
    report(raised_beside_the_rest)
    report(raised_twice)
    report(raised_alone)
    report(raised_again)
    report(raised_by_name)
    report(raised_from)
    links(raised_from)
    links(raised_alone)


if __name__ == "__main__":
    main()
