from typethon import inout
ITEMS = [[1, 2], [3]]


class Guard:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        global ITEMS
        ITEMS.clear()


class Noisy:
    def __str__(self) -> str:
        global ITEMS
        ITEMS.clear()
        return "noisy"


def ended() -> None:
    g = Guard("a")
    first = ITEMS[0]
    g = Guard("b")
    print(first, g.name)


def release(guards: inout[list[Guard]]) -> None:
    guards.clear()


def ended_in_a_list() -> None:
    guards = [Guard("a")]
    first = ITEMS[0]
    release(guards)
    print(first)


def formatted() -> None:
    n = Noisy()
    first = ITEMS[0]
    text = f"{n}"
    print(text, first)


def main() -> None:
    ended()
    ended_in_a_list()
    formatted()


if __name__ == "__main__":
    main()
