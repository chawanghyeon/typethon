from pathlib import Path

from support.native import both, build_extension, run_importing
from support.sanitized_module import sanitized_lines

TYPES = """from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass


@dataclass
class Item:
    n: int

    def twice(self) -> int:
        return self.n * 2


class Row:
    def __init__(self, xs: list[int]) -> None:
        self.xs: list[int] = xs[:]

    def __iter__(self) -> Iterator[int]:
        yield from self.xs


def count(n: int) -> Iterator[int]:
    yield from range(n)


def make(n: int) -> list[Item]:
    return [Item(k) for k in range(n)]


def broken(items: list[Item], n: int) -> int:
    copies = [Item(i.n) for i in items]
    return copies[n].n
"""

CALLS = """import gc
import weakref

import mod

log = []


def seen(name):
    def told(ref):
        log.append(name)
        try:
            mod.broken([mod.Item(1)], 5)
        except IndexError as e:
            log.append(str(e))

    return told


item = mod.Item(3)
ref, by_name = weakref.ref(item, seen("item")), weakref.WeakValueDictionary(a=item)
weakref.finalize(item, log.append, "last")
print(ref() is item, weakref.proxy(item).twice(), len(by_name))
del item
print(ref(), log, len(by_name))
numbers = mod.count(3)
ref = weakref.ref(numbers, seen("generator"))
print(next(numbers), ref() is numbers)
del numbers
print(ref(), log)
row = iter(mod.Row([1, 2]))
ref = weakref.ref(row)
print(list(row), ref() is row)
del row
print(ref(), [weakref.ref(x)() for x in mod.make(3)])
print(mod.Item, mod.Item.__module__, mod.Item.__name__, mod.Item.__qualname__, repr(mod.Item(1)))
"""


def test_an_object_of_a_module_takes_weak_references(tmp_path: Path) -> None:
    got, want = both(tmp_path, TYPES, CALLS)
    assert got == want
    assert sanitized_lines(TYPES, CALLS, tmp_path / "sanitized") == want.splitlines()


def test_a_module_loads_where_warnings_are_errors(tmp_path: Path) -> None:
    build_extension(TYPES, tmp_path)
    caller = "import warnings\n\nwarnings.simplefilter('error')\nimport mod\n\nprint(mod.Item(1), next(mod.count(3)))\n"
    got = run_importing(caller, tmp_path)
    assert (got.stdout, got.stderr) == ("Item(n=1) 0\n", "")
