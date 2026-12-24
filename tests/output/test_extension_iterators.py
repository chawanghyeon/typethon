from pathlib import Path

from support.native import both, module_output

GENERATORS = """from collections.abc import Callable, Generator, Iterator
from dataclasses import dataclass


@dataclass
class Box:
    items: list[str]

    def longest(self, least: int) -> Iterator[str]:
        for item in self.items:
            if len(item) >= least:
                yield item


SEEN: list[str] = []


def countdown(n: int) -> Iterator[int]:
    while n > 0:
        yield n
        n -= 1


def pairs(rows: list[list[str]], sep: str = "-") -> Iterator[tuple[int, str]]:
    try:
        for i, row in enumerate(rows):
            yield i, sep.join(row)
    finally:
        print("closed")


def summed(xs: list[int]) -> Generator[str, None, list[int]]:
    total: list[int] = []
    for x in xs:
        total.append(x * 2)
        yield f"at {x}"
    return total


def mapped(f: Callable[[int], int], n: int) -> Iterator[int]:
    for i in range(n):
        yield f(i)


def failing(n: int) -> Iterator[float]:
    for i in range(n, -1, -1):
        yield 1 / i


def grown(box: Box) -> Iterator[int]:
    for item in box.items:
        yield len(item)


def seen() -> Iterator[int]:
    for i in range(3):
        yield len(SEEN) + i


def see(s: str) -> None:
    global SEEN
    SEEN.append(s)
"""


SAME = """import gc

import mod
print(list(mod.countdown(3)), next(mod.countdown(2)), list(mod.failing(-2)))
found = mod.pairs([["a", "b"], ["c"]])
print(next(found))
found.close()
print(next(found, "end"), list(found))
for i, s in mod.pairs([["x"], ["y", "z"]], sep="+"):
    print(i, s)
found = mod.pairs([["q"]])
next(found)
del found
gc.collect()


def outer():
    print("result", (yield from mod.summed([1, 2])))


print(list(outer()), list(mod.mapped(lambda x: x * x, 4)))
for call in (lambda: mod.mapped(lambda x: 1 // x, 4), lambda: mod.failing(1)):
    try:
        for x in call():
            print(x)
    except ZeroDivisionError as e:
        print(type(e).__name__)
mod.see("s")
print(list(mod.seen()))
box = mod.Box(["aa", "b", "ccc"])
print(list(box.longest(2)), list(mod.grown(box)))
"""


def test_a_generator_python_calls_steps_ends_and_closes_as_in_cpython(tmp_path: Path) -> None:
    got, want = both(tmp_path, GENERATORS, SAME)
    assert got == want


BUSY = """import mod

box = mod.Box(["aa", "b"])
found = box.longest(1)
print(next(found))


def tried(change) -> None:
    try:
        change()
        print("changed")
    except RuntimeError as e:
        print(e)


tried(lambda: setattr(box, "items", []))
found.close()
tried(lambda: setattr(box, "items", ["z"]))
found = mod.seen()
next(found)
tried(lambda: mod.see("s"))
del found
tried(lambda: mod.see("s"))


def again(n):
    return next(again.inside) if n else n


again.inside = mod.mapped(again, 2)
try:
    print(list(again.inside))
except ValueError as e:
    print(e)
try:
    mod.countdown("x")
except TypeError as e:
    print(e)
"""


def test_what_a_running_generator_reads_stays_borrowed(tmp_path: Path) -> None:
    assert module_output(GENERATORS, BUSY, tmp_path).splitlines() == [
        "aa",
        "Already borrowed",
        "changed",
        "Already borrowed",
        "changed",
        "generator already executing",
        "countdown() argument 'n' must be int, not str",
    ]
