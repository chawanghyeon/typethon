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
