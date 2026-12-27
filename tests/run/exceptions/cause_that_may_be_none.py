class Failure:
    def __init__(self) -> None:
        self.last: Exception | None = None


def read(texts: list[str]) -> int:
    last: Exception | None = None
    for text in texts:
        try:
            return int(text)
        except ValueError as e:
            last = e
    raise RuntimeError("nothing worked") from last


def stored(failure: Failure) -> None:
    raise KeyError("k") from failure.last


def show(texts: list[str]) -> None:
    try:
        print(read(texts))
    except RuntimeError as e:
        print(e, repr(e.__cause__), e.__suppress_context__)


def main() -> None:
    show(["a", "7"])
    show(["a", "b"])
    show([])
    failure = Failure()
    for text in ["1", "x"]:
        try:
            print(int(text))
        except ValueError as e:
            failure.last = e
        try:
            stored(failure)
        except KeyError as e:
            print(repr(e), repr(e.__cause__), e.__suppress_context__)


if __name__ == "__main__":
    main()
