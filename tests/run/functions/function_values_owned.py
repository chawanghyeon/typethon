from collections.abc import Callable
from dataclasses import dataclass
from typing import Self

from typethon import inout, own


def add(a: int, b: int) -> int:
    return a + b


def sub(a: int, b: int) -> int:
    return a - b


OPS: dict[str, Callable[[int, int], int]] = {"+": add, "-": sub}


def adder(n: int) -> Callable[[int], int]:
    def inner(x: int) -> int:
        return x + n

    return inner


def greeter(name: str) -> Callable[[], str]:
    return lambda: "hello " + name


def joiner(words: own[list[str]]) -> Callable[[str], str]:
    return lambda sep: sep.join(words)


def twice(f: Callable[[int], int], x: int) -> int:
    return f(f(x))


def compose(f: own[Callable[[int], int]], g: own[Callable[[int], int]]) -> Callable[[int], int]:
    return lambda x: f(g(x))


@dataclass
class Button:
    label: str
    on_click: Callable[[str], str]


class Registry:
    def __init__(self) -> None:
        self.handlers: dict[str, Callable[[int], int]] = {}

    def register(self: inout[Self], name: str, handler: own[Callable[[int], int]]) -> None:
        self.handlers[name] = handler

    def run(self, name: str, value: int) -> int:
        return self.handlers[name](value)


def pick(name: str) -> Callable[[int, int], int] | None:
    return OPS.get(name)


def main() -> None:
    print(OPS["+"](2, 3), OPS["-"](9, 4))
    f = OPS["+"]
    g = f
    print(f(10, 20), g(1, 2))
    add3 = adder(3)
    add5 = adder(5)
    print(add3(1), add5(1), twice(add3, 0), twice(adder(10), 1))
    hi = greeter("bob")
    print(hi(), hi())
    print(joiner(["a", "b", "c"])("-"))
    button = Button("ok", lambda who: "clicked by " + who)
    print(button.label, button.on_click("ann"))
    reg = Registry()
    reg.register("double", lambda n: n * 2)
    reg.register("inc", adder(1))
    print(reg.run("double", 21), reg.run("inc", 41))
    both = compose(add3, add5)
    print(both(0), twice(both, 1))
    handlers = [add3, add5, adder(7)]
    print([h(1) for h in handlers])
    found = pick("-")
    if found is not None:
        print(found(5, 8))
    print(pick("*") is None)
    double: Callable[[int], int] = lambda n: n * 2  # noqa: E731
    print(double(4), twice(double, 3))
    print(adder(2)(3))


if __name__ == "__main__":
    main()
