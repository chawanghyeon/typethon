from pathlib import Path

from support.native import both, module_output
from support.sanitized_module import sanitized_lines

CHANGED = """from collections.abc import Callable

from typethon import inout, own


def pushed(xs: inout[list[int]], tell: Callable[[int], None]) -> None:
    tell(1)
    xs.append(9)


def counted(d: inout[dict[str, int]], tell: Callable[[int], None]) -> None:
    d["mine"] = 1
    tell(1)


def marked(s: inout[set[str]], tell: Callable[[int], None]) -> None:
    s.add("mine")
    tell(1)


def grown(b: inout[bytearray], tell: Callable[[int], None]) -> None:
    b.append(3)
    tell(1)


def failed(xs: inout[list[int]], d: inout[dict[str, int]], tell: Callable[[int], None]) -> None:
    d["late"] = 1
    tell(1)
    raise ValueError("own")


class Stopped(Exception):
    def __init__(self, step: int, items: own[list[int]]) -> None:
        super().__init__("stopped")
        self.step: int = step
        self.items: list[int] = items

    def moved(self: "inout[Stopped]", tell: Callable[[int], None]) -> None:
        self.step += 1
        tell(1)
"""

CHANGING = """import mod


def shown(call, *given):
    try:
        said = call(*given)
    except Exception as e:
        said = f"{type(e).__name__} {e} {e.__context__!r}"
    print(call.__name__, said)


xs, d, s, b = [5], {"a": 1}, {"a"}, bytearray(b"ab")
shown(mod.pushed, xs, xs.append)
shown(mod.pushed, xs, lambda n: xs.__setitem__(0, 7))
shown(mod.counted, d, lambda n: d.update(b=2))
shown(mod.counted, d, lambda n: d.update(a=2))
shown(mod.marked, s, s.clear)
shown(mod.marked, s, lambda n: s.clear())
shown(mod.grown, b, b.append)
print(xs, d, s, b)
shown(mod.failed, xs, d, xs.append)
print(xs, d)
for call, given in ((mod.pushed, xs), (mod.counted, d), (mod.marked, s), (mod.grown, b)):
    shown(call, given, abs)
    shown(call, given, lambda n: None)
print(xs, d, s, b)
e = mod.Stopped(1, [4])
items = e.items
shown(e.moved, lambda n: None)
print(e.step, e.items is items)
shown(e.moved, lambda n: setattr(e, "step", 50))
print(e.step)
"""

WHY = "during the call, which changes it too; change it before or after the call"


def test_an_object_that_python_changes_during_a_call_is_not_overwritten(tmp_path: Path) -> None:
    out = module_output(CHANGED, CHANGING, tmp_path).splitlines()
    assert out == [
        f"pushed RuntimeError Python code changed pushed() argument 'xs' {WHY} None",
        f"pushed RuntimeError Python code changed pushed() argument 'xs' {WHY} None",
        f"counted RuntimeError Python code changed counted() argument 'd' {WHY} None",
        f"counted RuntimeError Python code changed counted() argument 'd' {WHY} None",
        "marked TypeError set.clear() takes no arguments (1 given) None",
        f"marked RuntimeError Python code changed marked() argument 's' {WHY} None",
        f"grown RuntimeError Python code changed grown() argument 'b' {WHY} None",
        "[7, 1] {'a': 2, 'b': 2} set() bytearray(b'ab\\x01')",
        f"failed RuntimeError Python code changed failed() argument 'xs' {WHY} ValueError('own')",
        "[7, 1, 1] {'a': 2, 'b': 2}",
        "pushed TypeError result of abs() must be None, not int None",
        "pushed None",
        "counted TypeError result of abs() must be None, not int None",
        "counted None",
        "marked TypeError result of abs() must be None, not int None",
        "marked None",
        "grown TypeError result of abs() must be None, not int None",
        "grown None",
        "[7, 1, 1, 9] {'a': 2, 'b': 2, 'mine': 1} {'mine'} bytearray(b'ab\\x01\\x03\\x03')",
        "moved None",
        "2 True",
        f"moved RuntimeError Python code changed Stopped.moved() argument 'self' {WHY} None",
        "50",
    ]


LENT = """from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any, Self

from typethon import inout, own


@dataclass
class Item:
    count: int
    tags: list[str]


def run(f: Callable[[list[int]], None]) -> list[int]:
    xs = [3, 1, 2]
    f(xs)
    return xs


def rows(f: Callable[[list[list[int]]], int]) -> int:
    return f([[1], [2]])


def table(f: Callable[[dict[str, list[int]], set[int], bytearray], int]) -> int:
    return f({"a": [1]}, {1}, bytearray(b"a"))


def item(f: Callable[[Item], int]) -> int:
    return f(Item(1, ["a"]))


def items(f: Callable[[list[Item]], Item]) -> int:
    return f([Item(1, ["a"]), Item(2, [])]).count


def anything(f: Callable[[Any], int]) -> int:
    x: Any = {"a": [1]}
    return f(x)


def caught(f: Callable[[list[int]], int]) -> str:
    try:
        return str(f([1]))
    except RuntimeError as e:
        return f"caught {e}"


def each(xs: list[int], f: Callable[[int], None]) -> int:
    total = 0
    for x in xs:
        f(x)
        total += x
    return total


def deep(xs: list[Item], f: Callable[[int], None]) -> int:
    f(1)
    return sum(x.count for x in xs)


def packed(f: Callable[[int], None], *xs: list[int]) -> int:
    f(1)
    return len(xs)


def gen(xs: list[int]) -> Iterator[int]:
    for x in xs:
        yield x


class Held:
    def __init__(self, f: own[Callable[[int], None]]) -> None:
        self.f: Callable[[int], None] = f

    def go(self, xs: list[int]) -> int:
        self.f(1)
        return len(xs)


class Tally:
    def __init__(self) -> None:
        self.n: int = 0

    def __call__(self: inout[Self], x: int) -> None:
        self.n += x
"""

READING = """import mod


def shown(label, call, *given):
    try:
        said = call(*given)
    except Exception as e:
        said = f"{type(e).__name__} {e} {e.__context__!r}"
    print(label, said)


def raising(xs):
    xs.append(1)
    raise KeyError(3)


def count(item):
    item.count += 1
    return 5


shown("sort", mod.run, list.sort)
shown("read", mod.run, lambda xs: None)
shown("raise", mod.run, raising)
shown("caught", mod.caught, lambda xs: xs.append(1) or 1)
shown("row", mod.rows, lambda rows: rows[0].append(4) or 1)
shown("rows", mod.rows, lambda rows: len(rows[0]))
shown("dict", mod.table, lambda d, s, b: d.update(x=[1]) or 1)
shown("dict value", mod.table, lambda d, s, b: d["a"].append(1) or 1)
shown("set", mod.table, lambda d, s, b: s.add(9) or 1)
shown("bytearray", mod.table, lambda d, s, b: b.append(9) or 1)
shown("table", mod.table, lambda d, s, b: len(d) + len(s) + len(b))
shown("item", mod.item, count)
kept = []
shown("item kept", mod.item, lambda item: kept.append(item) or item.count)
print(count(kept[0]), kept)
shown("popped", mod.items, lambda items: items.pop())
shown("item of a list", mod.items, lambda items: items[count(items[0])])
shown("items", mod.items, lambda items: items[1])
shown("any", mod.anything, lambda a: a["a"].append(1) or 1)
shown("anything", mod.anything, lambda a: a["a"][0])
xs = [1, 2]
shown("each", mod.each, xs, lambda n: xs.append(n) if n == 1 else None)
print(xs)
shown("each", mod.each, xs, lambda n: None)
items = [mod.Item(1, [])]
shown("longer", mod.deep, items, lambda n: items.append(mod.Item(n, [])))
shown("counted", mod.deep, items, lambda n: count(items[0]))
shown("deep", mod.deep, items, lambda n: None)
print(count(items[0]), items)
shown("packed", mod.packed, xs.append, xs, [2])
shown("held", mod.Held(xs.append).go, xs)
shown("holding", mod.Held(lambda n: None).go, xs)
steps = mod.gen(xs)
xs.append(8)
shown("changed", list, steps)
shown("steps", list, mod.gen(xs))
steps = mod.gen(xs)
print(next(steps))
xs.append(9)
steps.close()
tally = mod.Tally()
shown("tally", mod.each, [1, 2], tally)
print(tally.n)
"""

COPY = "changed what the module gave it, which is a copy; return the changed value instead"
READ = "during the call, which reads a copy of it; change it before or after the call"


def test_a_callable_that_changes_what_it_was_given_raises(tmp_path: Path) -> None:
    assert module_output(LENT, READING, tmp_path).splitlines() == [
        f"sort RuntimeError list.sort() {COPY} None",
        "read [3, 1, 2]",
        f"raise RuntimeError raising() {COPY} KeyError(3)",
        f"caught caught <lambda>() {COPY}",
        f"row RuntimeError <lambda>() {COPY} None",
        "rows 1",
        f"dict RuntimeError <lambda>() {COPY} None",
        f"dict value RuntimeError <lambda>() {COPY} None",
        f"set RuntimeError <lambda>() {COPY} None",
        f"bytearray RuntimeError <lambda>() {COPY} None",
        "table 3",
        "item RuntimeError Already borrowed None",
        "item kept 1",
        "5 [Item(count=2, tags=['a'])]",
        f"popped RuntimeError <lambda>() {COPY} None",
        "item of a list RuntimeError Already borrowed None",
        "items 2",
        f"any RuntimeError <lambda>() {COPY} None",
        "anything 1",
        f"each RuntimeError Python code changed each() argument 'xs' {READ} None",
        "[1, 2, 1]",
        "each 4",
        f"longer RuntimeError Python code changed deep() argument 'xs' {READ} None",
        "counted RuntimeError Already borrowed None",
        "deep 2",
        "5 [Item(count=2, tags=[]), Item(count=1, tags=[])]",
        f"packed RuntimeError Python code changed packed() argument 'xs' {READ} None",
        f"held RuntimeError Python code changed Held.go() argument 'xs' {READ} None",
        "holding 5",
        f"changed RuntimeError Python code changed gen() argument 'xs' {READ} None",
        "steps [1, 2, 1, 1, 1, 8]",
        "1",
        "tally 3",
        "3",
    ]


def test_what_was_lent_to_a_callable_is_released(tmp_path: Path) -> None:
    assert sanitized_lines(LENT, READING, tmp_path)[-1] == "3"


IN_PLACE = """from typethon import inout


def bumped(d: inout[dict[str, int]], key: str) -> None:
    d[str(key)] = d.get(key, 0) + 1


def dropped(d: inout[dict[str, int]], key: str) -> None:
    del d[key]


def replaced(d: inout[dict[str, int]], keys: list[str]) -> None:
    d.clear()
    for key in keys:
        d[str(key)] = 7


def touched(names: inout[set[str]], name: str) -> None:
    names.add(str(name))
    names.discard("none")


def longer(xs: inout[list[float]], names: inout[list[str]], pairs: inout[list[tuple[int, str]]]) -> None:
    xs.append(1.5)
    names.append("z")
    pairs.append((0, ""))
"""

LOOPS = """import mod


class Word(str):
    pass


d = {"hole": 0, "a": 1, "b": 2, "c": 3, "d": 4}
del d["hole"]
seen = []
for key in d:
    seen.append(key)
    mod.bumped(d, key)
print(seen, d)
try:
    for key in d:
        mod.dropped(d, key)
except RuntimeError as e:
    print(e, d)
names, seen = {str(i) for i in range(50)}, []
for name in names:
    seen.append(name)
    mod.touched(names, name)
print(sorted(seen) == sorted(names), len(names))
for keys in (["c", "b", "d"], ["b"], ["q", "b", "r"], []):
    mod.replaced(d, keys)
    print(d)
xs, words, pairs = [float("nan"), -0.0, 2.5], [Word("w"), "v"], [(1, "a")]
first, word, pair = xs[0], words[0], pairs[0]
mod.longer(xs, words, pairs)
print(xs, xs[0] is first, words, words[0] is word, pairs, pairs[0] is pair)
"""


def test_a_loop_of_the_caller_over_what_a_call_changes_goes_on(tmp_path: Path) -> None:
    got, want = both(tmp_path, IN_PLACE, LOOPS)
    assert got == want


def test_what_a_call_changed_is_written_without_a_leak(tmp_path: Path) -> None:
    lines = sanitized_lines(CHANGED, CHANGING, tmp_path)
    assert lines[-1] == "50"
    again = sanitized_lines(IN_PLACE, LOOPS, tmp_path / "again")
    assert again[-1].endswith("True")
