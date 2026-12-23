def describe(exc: ValueError) -> str:
    return f"value error: {exc}"


def show(exc: Exception) -> None:
    print("shown", exc, str(exc))


def again(exc: Exception) -> None:
    show(exc)
    raise exc


def pick(n: int) -> str:
    try:
        if n == 0:
            raise ValueError("zero")
        if n == 1:
            raise ValueError("a" * 3)
        return "fine"
    except ValueError as err:
        return describe(err)


class Reporter:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def report(self, exc: Exception) -> str:
        return self.name + ": " + str(exc)


def main() -> None:
    print(pick(0), pick(1), pick(2))
    reporter = Reporter("log")
    for n in range(3):
        try:
            if n == 0:
                raise IndexError("out")
            if n == 1:
                raise RuntimeError("k")
            raise ZeroDivisionError("zero")
        except Exception as exc:
            show(exc)
            print(reporter.report(exc))
    try:
        try:
            raise ValueError("inner")
        except ValueError as err:
            again(err)
    except ValueError as caught:
        print("outer", caught)


if __name__ == "__main__":
    main()
