from collections.abc import Callable

from typethon import own

HOOKS: list[Callable[[int], int]] = []
NAMED: dict[str, Callable[[int], int]] = {}
LAST: Callable[[int], int] | None = None


class Button:
    def __init__(self, label: str, pressed: own[Callable[[str], str]]) -> None:
        self.label: str = label
        self.pressed: Callable[[str], str] = pressed

    def press(self) -> str:
        return self.pressed(self.label)


def twice(f: Callable[[int], int], n: int) -> int:
    return f(f(n))


def joined(f: Callable[[str, int], str], names: list[str]) -> str:
    return " ".join([f(name, at) for at, name in enumerate(names)])


def maybe(f: Callable[[int], int] | None, n: int) -> int:
    if f is None:
        return -n
    return f(n)


def told(f: Callable[[str], None]) -> None:
    f("first")
    f("second")


def hook(name: str, f: own[Callable[[int], int]]) -> None:
    global HOOKS, NAMED, LAST
    HOOKS.append(f)
    NAMED[name] = f
    LAST = f


def run(n: int) -> int:
    for f in list(HOOKS):
        n = f(n)
    return n


def run_named(name: str, n: int) -> int:
    f = NAMED.get(name)
    if f is None:
        return 0
    return f(n)


def run_last(n: int) -> int:
    return LAST(n) if LAST is not None else n


def forget() -> int:
    global HOOKS, NAMED, LAST
    count = len(HOOKS)
    HOOKS.clear()
    NAMED.clear()
    LAST = None
    print("forgotten")
    return count


def adder(by: int) -> Callable[[int], int]:
    return lambda n: n + by


def chosen(name: str) -> Callable[[int], int] | None:
    def double(n: int) -> int:
        return n * 2

    return double if name == "double" else None


def caught(f: Callable[[int], int]) -> str:
    try:
        return str(f(1))
    except ValueError as e:
        return f"caught {e}"


def sorted_by(words: list[str], key: Callable[[str], int]) -> list[str]:
    return sorted(words, key=lambda word: key(word))
