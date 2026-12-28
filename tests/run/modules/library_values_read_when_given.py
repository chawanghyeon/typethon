import atexit
from collections.abc import Callable
from functools import partial


class Log:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def close(self) -> None:
        print("close", self.name)


STEP: int = 1
LOG: Log = Log("unused")
WORDS: list[str] = []


def add(a: int, b: int) -> int:
    return a + b


def report(what: str, count: int) -> None:
    print(what, count, STEP)


def show(words: list[str]) -> None:
    print(len(words), words)


def raise_step(by: int) -> None:
    global STEP
    STEP += by


def opened() -> None:
    global LOG, WORDS
    LOG = Log("log")
    WORDS = ["a", "b"]


def main() -> None:
    opened()
    atexit.register(LOG.close)
    atexit.register(show, WORDS)
    n = 5
    table: dict[str, Callable[[int], int]] = {"a": partial(add, STEP), "b": partial(add, b=STEP), "n": partial(add, n)}
    atexit.register(report, "first", STEP)
    atexit.register(report, "local", count=n)
    n = 6
    print(table["a"](5), table["b"](6), table["n"](0), n)
    raise_step(100)
    print(table["a"](5), table["b"](6), STEP)
    atexit.register(report, "last", STEP)
    raise_step(1000)


if __name__ == "__main__":
    main()
