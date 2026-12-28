class Halt(KeyboardInterrupt):
    pass


class Quit(BaseException):
    pass


def caught_as() -> None:
    try:
        raise BaseExceptionGroup("stop", [KeyboardInterrupt(), ValueError("v")])
    except Exception as e:
        print("Exception", type(e).__name__)
    except BaseExceptionGroup as eg:
        print("BaseExceptionGroup", type(eg).__name__, len(eg.exceptions))


def clauses() -> None:
    try:
        raise BaseExceptionGroup("own", [Halt("h"), Quit("q"), ValueError("v")])
    except* ValueError as eg:
        print("values", type(eg).__name__, len(eg.exceptions))
    except* Quit as eg:
        print("quits", type(eg).__name__, len(eg.exceptions))
    except* KeyboardInterrupt as eg:
        print("halts", type(eg).__name__, len(eg.exceptions))


def refused() -> None:
    try:
        raise ExceptionGroup("x", [KeyboardInterrupt("k")])  # type: ignore
    except TypeError as e:
        print("TypeError", e)


def main() -> None:
    caught_as()
    clauses()
    refused()


if __name__ == "__main__":
    main()
