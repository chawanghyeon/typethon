from typethon import own
from collections.abc import Callable

ITEMS = [[1, 2, 3], [4]]


class Guard:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        global ITEMS
        ITEMS.clear()


class Failed(Exception):
    def __init__(self, guard: own[Guard]) -> None:
        super().__init__("failed")
        self.guard: Guard = guard


def make() -> Callable[[], str]:
    g = Guard("a")
    return lambda: g.name


def plain() -> str:
    return "plain"


def cleared() -> None:
    handlers = [make()]
    first = ITEMS[0]
    handlers.clear()
    print(first)


def replaced() -> None:
    handlers = {"a": make()}
    first = ITEMS[0]
    handlers["a"] = plain
    print(first)


def errors_cleared() -> None:
    errors: list[Exception] = []
    errors.append(Failed(Guard("a")))
    first = ITEMS[0]
    errors.clear()
    print(first)


def main() -> None:
    cleared()
    replaced()
    errors_cleared()


if __name__ == "__main__":
    main()
