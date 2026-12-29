from pathlib import Path

from support.native import both
from support.sanitized_module import sanitized_lines

MODULE = """from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from typethon import inout, own


@dataclass
class Button:
    label: str
    pressed: Callable[[str], str]
    others: list[Callable[[str], str]] = field(default_factory=list)
    named: dict[str, tuple[int, Callable[[str], str]]] = field(default_factory=dict)
    last: Callable[[str], str] | None = None

    def press(self) -> str:
        return self.pressed(self.label)

    def add(self: inout["Button"], other: own[Callable[[str], str]]) -> None:
        self.others.append(other)


@dataclass
class Panel:
    buttons: list[Button]
    size: int


@dataclass
class Row:
    cells: list[int]

    def __iter__(self) -> Iterator[int]:
        yield from self.cells


@dataclass
class Listeners:
    calls: list[Callable[[str], str]]

    def __iter__(self) -> Iterator[str]:
        try:
            for call in self.calls:
                yield call("item")
        finally:
            print("listeners end")


def answers(ask: Callable[[str], str], names: list[str]) -> Iterator[str]:
    try:
        for name in names:
            yield ask(name)
    finally:
        print("answers end", ask("end"))


def kept(ask: own[Callable[[str], str]], count: int) -> Iterator[str]:
    held = [ask]
    for i in range(count):
        yield held[0](str(i))


def outer(ask: Callable[[str], str]) -> Iterator[str]:
    yield "first"
    for text in answers(ask, ["x", "y"]):
        yield text


def presses(button: Button) -> Iterator[str]:
    while True:
        yield button.press()


def wrapped(text: str, ask: own[Callable[[str], str]]) -> Button:
    return Button(text, lambda given: ask(given + text))
"""

CALLER = """import gc
import weakref

import mod


class Owner:
    def __init__(self):
        self.held = []

    def answer(self, text):
        return text + "!"


def gone(make):
    owner = Owner()
    make(owner)
    seen = weakref.ref(owner)
    del owner
    gc.collect()
    return seen() is None


def button(owner):
    owner.button = mod.Button("b", owner.answer)


def in_list(owner):
    owner.button = mod.Button("b", str.upper, [str.lower, owner.answer])


def in_dict(owner):
    owner.button = mod.Button("b", str.upper, [], {"a": (1, owner.answer)})


def optional(owner):
    owner.button = mod.Button("b", str.upper, [], {}, owner.answer)


def added(owner):
    owner.button = mod.Button("b", str.upper)
    owner.button.add(owner.answer)


def nested(owner):
    owner.panel = mod.Panel([mod.Button("a", str.upper), mod.Button("b", owner.answer)], 2)


def closure(owner):
    owner.button = mod.wrapped("w", owner.answer)
    print(owner.button.press())


def fresh(owner):
    owner.steps = mod.answers(owner.answer, ["a", "b"])


def begun(owner):
    owner.steps = mod.answers(owner.answer, ["a", "b"])
    print(next(owner.steps))


def local(owner):
    owner.steps = mod.kept(owner.answer, 3)
    print(next(owner.steps))


def delegated(owner):
    owner.steps = mod.outer(owner.answer)
    print(next(owner.steps), next(owner.steps))


def over_object(owner):
    owner.steps = mod.presses(mod.Button("b", owner.answer))
    print(next(owner.steps))


def over_class(owner):
    owner.steps = iter(mod.Listeners([owner.answer, owner.answer]))
    print(next(owner.steps))


def ended(owner):
    owner.steps = mod.answers(owner.answer, ["a"])
    print(list(owner.steps))


for make in [button, in_list, in_dict, optional, added, nested, closure, fresh, begun, local, delegated,
             over_object, over_class, ended]:
    print(make.__name__, gone(make))


def own_method():
    button = mod.Button("b", str.upper)
    button.pressed = button.__class__.press.__get__(button)
    seen = weakref.ref(button)
    del button
    gc.collect()
    return seen() is None


def own_step():
    steps = []
    steps.append(mod.presses(mod.Button("b", lambda text: str(len(steps)))))
    print(next(steps[0]))
    seen = weakref.ref(steps[0])
    del steps
    gc.collect()
    return seen() is None


print("own method", own_method())
print("own step", own_step())
gc.set_threshold(1)
busy = Owner()
busy.panel = mod.Panel([mod.Button("a", lambda text: str([[text] for _ in range(3)])), mod.Button("b", busy.answer)], 2)
busy.steps = mod.answers(lambda text: str([[text], [busy.answer(text)]]), ["a", "b"])
print([shown.press() for shown in busy.panel.buttons], list(busy.steps))
gc.set_threshold(700)
alive = Owner()
button(alive)
fresh(alive)
gc.collect()
print(alive.button.press(), list(alive.steps))
print(gc.is_tracked(mod.Row([1])), list(mod.Row([1, 2])))
"""


def test_a_cycle_through_a_callable_is_collected(tmp_path: Path) -> None:
    got, want = both(tmp_path, MODULE, CALLER)
    assert got.replace("False [1, 2]", "True [1, 2]") == want


def test_collecting_leaves_memory_clean(tmp_path: Path) -> None:
    assert sanitized_lines(MODULE, CALLER, tmp_path)[-1] == "False [1, 2]"


CHAIN = """from collections.abc import Callable, Iterator
from dataclasses import dataclass


@dataclass
class Slot:
    f: Callable[[int], int]

    def __call__(self, n: int) -> int:
        return self.f(n)


def steps(f: Callable[[int], int]) -> Iterator[int]:
    yield f(1)
"""
CHAIN_CALLER = """
import mod


class Held:
    def __init__(self, inner):
        self.inner = inner

    def __call__(self, n):
        return n


for make in (mod.Slot, lambda f: Held(mod.steps(f))):
    s = abs
    for _ in range(100_000):
        s = make(s)
    del s
    print("freed")
print(mod.Slot(mod.Slot(abs))(-3))
"""


def test_a_long_chain_of_objects_is_freed_without_deep_recursion(tmp_path: Path) -> None:
    got, want = both(tmp_path, CHAIN, CHAIN_CALLER)
    assert got == want


LINKS = """from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass

from typethon import own


@dataclass
class Link:
    after: Link | None
    calls: list[Callable[[int], int]]


def chained(n: int, f: own[Callable[[int], int]]) -> Link:
    head = Link(None, [f])
    for _ in range(n):
        head = Link(head, [])
    return head


def last(link: Link, n: int) -> int:
    while link.after is not None:
        link = link.after
    return link.calls[0](n)


def waiting(n: int, f: own[Callable[[int], int]]) -> Iterator[int]:
    link = chained(n, f)
    yield n
    yield last(link, n)
"""
LINKS_CALLER = """import gc
import weakref

import mod


class Owner:
    def answer(self, n):
        return n + 1


for n in (0, 10, 900, 1500, 3000):
    for keeps in (False, True):
        owner = Owner()
        owner.link = mod.chained(n, owner.answer)
        owner.steps = mod.waiting(n, owner.answer)
        print(next(owner.steps))
        gc.collect()
        if keeps:
            print(mod.last(owner.link, n), next(owner.steps))
        seen = weakref.ref(owner)
        del owner
        gc.collect()
        print(n, seen() is None)
"""


def test_a_callable_at_the_end_of_a_long_chain_of_links_is_found(tmp_path: Path) -> None:
    got, want = both(tmp_path, LINKS, LINKS_CALLER)
    assert got == want
    assert sanitized_lines(LINKS, LINKS_CALLER, tmp_path / "address") == want.splitlines()


LEFT_OUT = """from collections.abc import Callable, Iterator


class Ranked:
    def __init__(self, numbers: list[int], better: Callable[[int, int], bool] | None = None) -> None:
        self.best: int = numbers[0]
        for number in numbers:
            if number < self.best if better is None else better(number, self.best):
                self.best = number


def above(numbers: list[int]) -> Iterator[int]:
    ranked = Ranked(numbers)
    for number in numbers:
        yield number - ranked.best
"""

LEFT_OUT_CALLER = """import gc

import mod

steps = mod.above([4, 2, 9])
print(next(steps))
gc.collect()
print(list(steps), mod.Ranked([4, 2, 9], lambda new, old: new > old).best)
gc.collect()
"""


def test_a_generator_waits_beside_an_optional_callable_that_was_left_out(tmp_path: Path) -> None:
    got, want = both(tmp_path, LEFT_OUT, LEFT_OUT_CALLER)
    assert got == want
    assert sanitized_lines(LEFT_OUT, LEFT_OUT_CALLER, tmp_path / "address") == want.splitlines()
