from pathlib import Path

from support.native import both, module_output
from support.sanitized_module import sanitized_lines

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


UNSTARTED = """from collections.abc import Iterator
from contextlib import contextmanager
from typing import Self

from typethon import inout

TOTALS: dict[str, int] = {}


class Log:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def add(self: inout[Self], line: str) -> int:
        self.lines.append(line)
        return len(self.lines)


@contextmanager
def noted(log: inout[Log], name: str) -> Iterator[int]:
    global TOTALS
    TOTALS[name] = TOTALS.get(name, 0) + 1
    yield log.add(name)
    log.add("/" + name)


def drained(log: inout[Log]) -> Iterator[str]:
    global TOTALS
    while log.lines:
        TOTALS["drained"] = TOTALS.get("drained", 0) + 1
        yield log.lines.pop()


def totals() -> dict[str, int]:
    return TOTALS.copy()
"""
UNSTARTED_CALLS = """import mod

log = mod.Log()


@mod.noted(log, "job")
def job(n):
    return n


print(job(1), job(2), log.lines, mod.totals())
log.lines = []
first, second = mod.drained(log), mod.drained(log)
log.add("a")
log.add("b")
print(next(first))
first.close()
print(list(second), log.lines, mod.totals())
third = mod.drained(log)
third.close()
print(log.add("c"), list(third))
fourth = mod.drained(log)
try:
    fourth.throw(KeyError("k"))
except KeyError as e:
    print(repr(e), log.add("d"))
del fourth
print(log.lines)
"""


def test_a_generator_borrows_from_its_first_step_on(tmp_path: Path) -> None:
    got, want = both(tmp_path, UNSTARTED, UNSTARTED_CALLS)
    assert got == want


def test_a_generator_that_cannot_borrow_at_its_first_step_may_be_stepped_again(tmp_path: Path) -> None:
    calls = """import mod

log = mod.Log()
log.add("a")
log.add("b")
first, second = mod.drained(log), mod.drained(log)
print(next(first))
try:
    next(second)
except RuntimeError as e:
    print(e)
first.close()
print(next(second), list(second))
"""
    assert module_output(UNSTARTED, calls, tmp_path).splitlines() == ["b", "Already borrowed", "a []"]


UNSETTLED = """from collections.abc import Callable, Generator, Iterator
from dataclasses import dataclass
from fractions import Fraction


@dataclass
class Shares:
    parts: list[Fraction]

    def __iter__(self) -> Iterator[Fraction]:
        return iter(self.parts)


def halves(n: int) -> Generator[Fraction, None, list[Fraction]]:
    for i in range(n):
        yield Fraction(i, 2)
    return [Fraction(n, 2)]


def inverted(f: Callable[[int], int], n: int) -> Iterator[int]:
    for i in range(n, -1, -1):
        yield f(i) // i


def size(xs: list[int]) -> int:
    return len(xs)


def guarded(n: int) -> Iterator[int]:
    try:
        for i in range(n):
            yield i
    finally:
        print("left", 10 // (n - 3))
"""
ENTERED = """from fractions import Fraction

import mod

made = Fraction.__new__
waiting = []


def entered(cls, *args, **named):
    while waiting:
        try:
            print("inside", waiting.pop()())
        except (StopIteration, ValueError) as e:
            print("inside", type(e).__name__, e)
    return made(cls, *args, **named)


def emptied(steps):
    try:
        return next(steps)
    except StopIteration as e:
        return e.value


Fraction.__new__ = staticmethod(entered)
"""
RESULTS = """found = mod.halves(1)
print(next(found))
waiting += [lambda: next(found), lambda: found.close()]
print(emptied(found), list(found))
walked = iter(mod.Shares([Fraction(1, 2)]))
waiting.append(lambda: next(walked, "end"))
print(next(walked), list(walked))
"""


def test_python_that_runs_while_an_item_crosses_finds_the_generator_running(tmp_path: Path) -> None:
    lines = sanitized_lines(UNSETTLED, ENTERED + RESULTS, tmp_path)
    busy = "inside ValueError generator already executing"
    assert lines == ["0", busy, busy, "[Fraction(1, 2)] []", "inside end", "1/2 []"]


ENDINGS = """import gc
import sys

import mod


class Said:
    def __call__(self, n):
        return n

    def __del__(self):
        sizes.append(mod.size([1, 2]))


sizes = []


try:
    print(list(mod.inverted(Said(), 1)))
except ZeroDivisionError as e:
    print(type(e).__name__)


def told(gone):
    print("ignored", type(gone.exc_value).__name__)


sys.unraisablehook = told
found = mod.guarded(3)
print(next(found))
try:
    found.close()
except ZeroDivisionError as e:
    print("closed", type(e).__name__)
print(found.close(), list(found))
found = mod.guarded(3)
print(next(found))
del found
gc.collect()
found = mod.guarded(4)
print(next(found), found.close())
print(mod.guarded(3).close(), sizes)
"""


def test_an_error_at_the_end_of_a_generator_reaches_the_caller(tmp_path: Path) -> None:
    got, want = both(tmp_path, UNSETTLED, ENDINGS)
    assert got == want
    assert sanitized_lines(UNSETTLED, ENDINGS, tmp_path / "again") == want.splitlines()


CLOSING = """from collections.abc import Callable, Iterator


def steps(n: int) -> Iterator[int]:
    try:
        for i in range(n):
            yield i
    except BaseException as e:
        print("undo", type(e).__name__, repr(e))
        raise
    print("all")


def each(f: Callable[[int], int], n: int) -> Iterator[int]:
    for i in range(n):
        yield f(i)
"""

CLOSED = """import mod

found = mod.steps(3)
print(next(found), found.close(), list(found))
found = mod.steps(3)
print(next(found))
del found
print(list(mod.steps(2)))
ended = StopIteration(7)


def stops(n):
    raise ended


try:
    list(mod.each(stops, 2))
except RuntimeError as e:
    print(e, e.__cause__ is ended, e.__context__ is ended, e.__suppress_context__)
"""


def test_closing_a_generator_runs_its_handler_and_a_stop_inside_it_is_the_cause(tmp_path: Path) -> None:
    got, want = both(tmp_path, CLOSING, CLOSED)
    assert got == want
    assert sanitized_lines(CLOSING, CLOSED, tmp_path / "again") == want.splitlines()


STUBBORN = """from collections.abc import Generator, Iterator


def stubborn(n: int) -> Iterator[str]:
    kept = ["k"] * n
    for i in range(n):
        try:
            yield f"at {i}"
        except GeneratorExit:
            print("ignored", len(kept))
            yield f"again {i}"
    print("end")


def over(n: int) -> Iterator[str]:
    yield "over"
    yield from stubborn(n)


def result(n: int) -> Generator[int, None, list[str]]:
    try:
        yield n
    except GeneratorExit:
        return ["closed"] * n
    return ["ended"]


def named(text: str) -> Iterator[int]:
    try:
        yield 1
    except GeneratorExit:
        raise GeneratorExit(text)
"""
GOES_ON = """import gc
import sys

import mod

sys.unraisablehook = lambda told: print("unraisable", type(told.exc_value).__name__, told.exc_value)


def tried(call):
    try:
        print(call())
    except RuntimeError as e:
        print("RuntimeError", e)


steps = mod.stubborn(3)
print(next(steps))
tried(steps.close)
print("goes on", next(steps, "over"))
print(list(steps), steps.close())
steps = mod.stubborn(2)
print(next(steps))
tried(steps.close)
del steps
gc.collect()
steps = mod.stubborn(2)
print(next(steps))
del steps
gc.collect()
steps = mod.over(2)
print(next(steps), next(steps))
tried(steps.close)
print(list(steps))
for steps in (mod.result(2), mod.named("text")):
    print(next(steps))
    tried(steps.close)
    print(steps.close(), list(steps))
steps = mod.result(2)
print(next(steps))
del steps
gc.collect()
print(mod.result(1).close(), mod.stubborn(1).close())
"""


def test_a_generator_that_yields_when_it_is_closed_goes_on(tmp_path: Path) -> None:
    got, want = both(tmp_path, STUBBORN, GOES_ON)
    assert got == want
    assert sanitized_lines(STUBBORN, GOES_ON, tmp_path / "again") == want.splitlines()
