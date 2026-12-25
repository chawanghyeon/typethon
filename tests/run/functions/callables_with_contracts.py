from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TypeVar

from typethon import inout, own

T = TypeVar("T")


@dataclass
class Store:
    names: list[str] = field(default_factory=list)
    count: int = 0


def add(store: inout[Store], name: str) -> bool:
    store.names.append(name)
    store.count += 1
    return True


def clear(store: inout[Store], name: str) -> bool:
    store.names = []
    return name == "all"


def show(store: Store, name: str) -> bool:
    print(name, store.names, store.count)
    return False


def shout(store: inout[Store], name: str, times: int = 2) -> bool:
    store.names.extend([name.upper()] * times)
    return True


def total(xs: own[list[int]]) -> int:
    xs.append(100)
    return sum(xs)


def joined(text: own[str]) -> str:
    return text + "!"


def longest(xs: list[int]) -> int:
    return max(xs, default=0)


ACTIONS: dict[str, Callable[[inout[Store], str], bool]] = {
    "add": add,
    "clear": clear,
    "show": show,
    "shout": shout,
}


class Bot:
    def __init__(self, act: own[Callable[[inout[Store], str], bool]]) -> None:
        self.act: Callable[[inout[Store], str], bool] = act
        self.store: Store = Store()

    def run(self, name: str) -> bool:
        kept = Store([name])
        return self.act(kept, name) and kept.count > 0


def finish(xs: own[list[int]], use: Callable[[own[list[int]]], int]) -> int:
    return use(xs)


def change(value: inout[T], step: Callable[[inout[T]], None]) -> None:
    step(value)
    step(value)


def grow(xs: inout[list[int]]) -> None:
    xs.append(len(xs))


def run(command: str, store: inout[Store], name: str) -> None:
    print(command, ACTIONS[command](store, name))


def main() -> None:
    store = Store()
    for command, name in [("add", "a"), ("shout", "b"), ("show", "now"), ("clear", "all"), ("show", "then")]:
        run(command, store, name)
    print(Bot(add).run("x"), Bot(show).run("y"))
    print(finish([1, 2], total), finish([1, 2], longest), finish([4], lambda xs: len(xs) * 2))
    ends: list[Callable[[own[str]], str]] = [joined, lambda text: text * 2]
    print([end("a" + "b") for end in ends])
    xs = [5]
    change(xs, grow)
    print(xs)
    local = 3

    def by_local(items: inout[list[int]]) -> None:
        items.append(local)

    change(xs, by_local)
    print(xs)


if __name__ == "__main__":
    main()
