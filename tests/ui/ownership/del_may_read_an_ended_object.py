from collections.abc import Callable

from typethon import own


class Part:
    def __init__(self, on_close: own[Callable[[], None]]) -> None:
        self.on_close: Callable[[], None] = on_close

    def __del__(self) -> None:
        self.on_close()


class Shop:
    def __init__(self, name: str, part: own[Part]) -> None:
        self.name: str = name
        self.part: Part = part


class Door:
    def __init__(self, name: str, on_end: own[Callable[[int], None]]) -> None:
        self.name: str = name
        self.on_end: Callable[[int], None] = on_end

    def __del__(self) -> None:
        self.on_end(1)


class Counter:
    def __init__(self, on_change: own[Callable[[str], None]]) -> None:
        self.count: int = 0
        self.on_change: Callable[[str], None] = on_change

    def __del__(self) -> None:
        self.on_change("counter")


def quietly() -> None:
    print("closed")


def silently(step: int) -> None:
    print("ended", step)


def ignored(what: str) -> None:
    print("ignored", what)


SHOP = Shop("corner", Part(quietly))
LEFT = Door("left", silently)
RIGHT = Door("right", silently)
COUNTER = Counter(ignored)


def named() -> None:
    print("closed", SHOP.name)


def left_named(step: int) -> None:
    print("ended", LEFT.name, step)


def right_named(step: int) -> None:
    print("ended", RIGHT.name, step)


def raised(what: str) -> None:
    global COUNTER
    COUNTER.count += 1
    print("raised", what)


def main() -> None:
    shop = Shop("other", Part(named))
    first = Door("first", left_named)
    second = Door("second", right_named)
    counter = Counter(raised)
    print(shop.name, first.name, second.name, counter.count)


if __name__ == "__main__":
    main()
