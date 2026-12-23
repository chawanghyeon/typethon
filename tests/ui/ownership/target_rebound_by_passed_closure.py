from collections.abc import Callable
from dataclasses import dataclass


@dataclass
class Box:
    n: int
    items: list[int]


def text(f: Callable[[], str]) -> str:
    return f()


def number(f: Callable[[], int]) -> int:
    return f()


def listed(f: Callable[[], list[int]]) -> list[int]:
    return f()


def tagged(f: Callable[[], set[int]]) -> set[int]:
    return f()


def text_grown() -> None:
    s = "a"

    def longer() -> str:
        nonlocal s
        s += "b" * 60
        return "c"

    s += text(longer)
    print(s)


def text_through_lambda() -> None:
    s = "x"

    def other() -> str:
        nonlocal s
        s = "z"
        return "y"

    s += text(lambda: other())
    print(s)


def text_repeated() -> None:
    s = "ab"

    def other() -> int:
        nonlocal s
        s = "z"
        return 2

    s *= number(other)
    print(s)


def list_renewed() -> None:
    xs = [1]

    def fresh() -> list[int]:
        nonlocal xs
        xs = [2]
        return [3]

    xs += listed(fresh)
    print(xs)


def set_renewed() -> None:
    tags = {1}

    def fresh() -> set[int]:
        nonlocal tags
        tags = {50}
        return {2}

    tags |= tagged(fresh)
    print(tags)


def owner_of_a_number() -> None:
    box = Box(1, [1])

    def swap() -> int:
        nonlocal box
        box = Box(100, [100])
        return 5

    box.n += number(swap)
    print(box)


def owner_of_a_list() -> None:
    box = Box(1, [1])

    def renew() -> list[int]:
        nonlocal box
        box = Box(200, [200])
        return [7]

    box.items += listed(renew)
    print(box)


def main() -> None:
    text_grown()
    text_through_lambda()
    text_repeated()
    list_renewed()
    set_renewed()
    owner_of_a_number()
    owner_of_a_list()


if __name__ == "__main__":
    main()
