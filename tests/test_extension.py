from pathlib import Path

import pytest
from native import GUARD, PROGRAMS, both, build_extension, expected_output, reported, run_as_module, run_importing

from typethon.errors import CompileError

MODULE = """def scale(x: float, k: int = 2) -> float:
    return x * k


def shout(s: str, times: int) -> str:
    out = ""
    for _ in range(times):
        out += s.upper()
    return out


def is_even(n: int) -> bool:
    return n % 2 == 0


def flip(b: bool) -> bool:
    return not b


def greet(name: str) -> None:
    print("hi", name)
"""

CALLS = """import mod

print(mod.scale(1.5), mod.scale(2.0, k=3), mod.shout("ab", 3), mod.shout(times=1, s="é"))
print(mod.is_even(10), mod.is_even(7), mod.is_even(True), mod.flip(False))
print(mod.greet("kim"))
"""

BAD_CALLS = [
    "mod.shout('a')",
    "mod.shout()",
    "mod.shout('a', 1, 2)",
    "mod.shout('a', times=1, s='b')",
    "mod.shout('a', 1, x=2)",
    "mod.scale()",
    "mod.scale(1.0, 2, 3)",
    "mod.greet(name='a', other=1)",
]


def test_a_compiled_module_returns_what_the_source_returns(tmp_path: Path) -> None:
    got, want = both(tmp_path, MODULE, CALLS)
    assert got == want


def test_wrong_arguments_raise_the_errors_cpython_raises(tmp_path: Path) -> None:
    got, want = both(tmp_path, MODULE, reported(BAD_CALLS))
    assert got == want


def test_an_argument_of_the_wrong_type_raises_type_error_and_an_int_becomes_a_float(tmp_path: Path) -> None:
    build_extension(MODULE, tmp_path)
    calls = ["mod.shout(1, 2)", "mod.is_even(1.5)", "mod.scale('x')", "mod.flip(1)", "mod.shout('\\ud800', 1)"]
    got = run_importing(reported(calls) + "print(mod.scale(2))\n", tmp_path)
    assert got.stdout.splitlines()[:4] == [
        "TypeError shout() argument 's' must be str, not int",
        "TypeError is_even() argument 'n' must be int, not float",
        "TypeError scale() argument 'x' must be float, not str",
        "TypeError flip() argument 'b' must be bool, not int",
    ]
    assert got.stdout.splitlines()[4].startswith("UnicodeEncodeError ")
    assert got.stdout.splitlines()[5] == "4.0"


RETURNS = """def squares(n: int) -> list[int]:
    return [i * i for i in range(n)]


def words(s: str) -> list[str]:
    return s.split()


def index(s: str) -> dict[str, list[int]]:
    out: dict[str, list[int]] = {}
    for i, w in enumerate(s.split()):
        if w not in out:
            out[w] = []
        out[w].append(i)
    return out


def pair(n: int) -> tuple[int, str, float, bool]:
    return (n, str(n), n / 2, n > 0)


def half(n: int) -> int | None:
    if n % 2 == 1:
        return None
    return n // 2


def grid(n: int) -> list[list[float]]:
    return [[k * 0.5 for k in range(i)] for i in range(n)]


def found(s: str) -> list[tuple[str, int | None]]:
    return [(str(w), len(w) if len(w) > 1 else None) for w in s.split()]


def flags(n: int) -> dict[int, bool]:
    out: dict[int, bool] = {}
    for i in range(n):
        out[i] = i % 3 == 0
    return out


def thinned(n: int) -> dict[str, list[int]]:
    out: dict[str, list[int]] = {}
    for i in range(n):
        out[str(i)] = [i]
        if i % 3 == 1:
            del out[str(i - 1)]
    return out
"""

RETURN_CALLS = """import mod

print(mod.squares(5), mod.squares(0), mod.words("a bé  c"))
print(mod.index("x y x z y x"), mod.pair(3), mod.pair(-4))
print(mod.half(3), mod.half(8), mod.grid(4))
print(mod.found("ab c déf"), mod.flags(5), mod.thinned(40), mod.thinned(0))
"""


def test_a_function_returns_lists_dicts_tuples_and_optionals_to_python(tmp_path: Path) -> None:
    got, want = both(tmp_path, RETURNS, RETURN_CALLS)
    assert got == want


def test_a_function_may_share_a_name_with_a_helper_of_the_module(tmp_path: Path) -> None:
    module = "def result(n: int) -> int:\n    return n + 1\n\n\ndef bind(s: str) -> str:\n    return s + s\n"
    got, want = both(tmp_path, module, "import mod\n\nprint(mod.result(1), mod.bind('a'))\n")
    assert got == want == "2 aa\n"


SILENT_CALLS = """import io, sys, mod


class Counting(io.StringIO):
    calls = 0

    def write(self, s: str) -> int:
        Counting.calls += 1
        return super().write(s)


sys.stdout = Counting()
mod.is_even(1)
mod.shout("a", 2)
calls = Counting.calls
sys.stdout = sys.__stdout__
print(calls)
"""


def test_a_call_that_prints_nothing_writes_nothing_to_sys_stdout(tmp_path: Path) -> None:
    got, want = both(tmp_path, MODULE, SILENT_CALLS)
    assert got == want


NESTED_CALL = """import sys, mod

written = []


class Out:
    def write(self, text):
        written.append((text, mod.two(), mod.parse("1")))
        return len(text)


sys.stdout = Out()
mod.loud(50000)
sys.stdout = sys.__stdout__
print(len(written), "".join(w[0] for w in written) == "é\\n" * 50000, {w[1:] for w in written})
"""


def test_a_call_from_sys_stdout_write_during_a_call_writes_each_piece_once(tmp_path: Path) -> None:
    module = 'def loud(n: int) -> None:\n    for _ in range(n):\n        print("é")\n\n\n'
    module += "def two() -> int:\n    return 2\n\n\ndef parse(s: str) -> int:\n    return int(s)\n"
    build_extension(module, tmp_path)
    got = run_importing(NESTED_CALL, tmp_path)
    assert (got.returncode, got.stdout) == (0, "100000 True {(2, 1)}\n")


def test_importing_a_program_does_not_run_its_main(tmp_path: Path) -> None:
    program = (
        'def twice(n: int) -> int:\n    return 2 * n\n\n\ndef main() -> None:\n    print("main", twice(4))\n' + GUARD
    )
    got, want = both(tmp_path, program, "import mod\n\nprint(mod.twice(3))\nmod.main()\n")
    assert got == want == "6\nmain 8\n"


def test_an_inout_parameter_python_cannot_pass_yet_is_a_compile_error(tmp_path: Path) -> None:
    source = "from typethon import inout\n\n\ndef grow(xs: inout[list[int]]) -> None:\n    xs.append(1)\n"
    with pytest.raises(CompileError, match="cannot be called from Python: `xs` is inout list"):
        build_extension(source, tmp_path)


ARGUMENTS = """from typethon import own


def total(xs: list[int]) -> int:
    return sum(xs)


def lengths(words: list[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for w in words:
        out[str(w)] = len(w)
    return out


def count(d: dict[str, list[int]]) -> int:
    n = 0
    for k in d:
        n += len(d[k]) * len(k)
    return n


def swap(t: tuple[int, str]) -> tuple[str, int]:
    return (str(t[1]), t[0])


def first(xs: list[int] | None) -> int:
    if xs is None:
        return -1
    if not xs:
        return -2
    return xs[0]


def norm(v: list[float]) -> float:
    return sum((x * x for x in v), 0.0)


def grid_sum(g: list[list[int]]) -> int:
    return sum(sum(row) for row in g)


def trues(d: dict[int, bool]) -> list[int]:
    return [k for k in d if d[k]]


def taken(xs: own[list[str]]) -> list[str]:
    xs.append("end")
    return xs


def tagged(xs: own[list[str]], tag: str) -> list[str]:
    xs.append(str(tag))
    return xs


def maybe(n: int | None = None) -> str:
    return "none" if n is None else str(n)


def corner(
    p: own[tuple[int, str]] = (1, "a"), q: tuple[int, int] | None = (2, -3), k: int = -1
) -> tuple[tuple[int, str], tuple[int, int] | None, int]:
    return p, q, k
"""

ARGUMENT_CALLS = """import mod

print(mod.total([1, 2, 3]), mod.total([]), mod.lengths(["ab", "é", "ab"]), mod.count({"ab": [1, 2], "c": []}))
print(mod.swap((4, "x")), mod.first(None), mod.first([]), mod.first([7, 8]), mod.norm([1, 2.5]))
print(mod.grid_sum([[1, 2], [], [3]]), mod.trues({3: True, 1: False, 2: True}), mod.taken(["a"]))
print(mod.tagged(["x"], "y"), mod.maybe(), mod.maybe(None), mod.maybe(5), mod.total([True, 2]))
print(mod.corner(), mod.corner((5, "b"), None, 2))
"""

BAD_ARGUMENTS = [
    "mod.total((1, 2))",
    "mod.total([1, 'a'])",
    "mod.grid_sum([[1], [2, 'x']])",
    "mod.count({'a': [1], 2: [3]})",
    "mod.count({'a': [1], 'b': 3})",
    "mod.swap((1,))",
    "mod.swap([1, 'a'])",
    "mod.swap((1, 2))",
    "mod.first('x')",
    "mod.first([None])",
    "mod.maybe('x')",
    "mod.lengths(['a', 'b', 3])",
    "mod.tagged(['a'], 3)",
]


def test_a_function_takes_lists_dicts_tuples_and_optionals_from_python(tmp_path: Path) -> None:
    got, want = both(tmp_path, ARGUMENTS, ARGUMENT_CALLS)
    assert got == want


def test_an_item_of_the_wrong_type_raises_type_error_naming_where_it_is(tmp_path: Path) -> None:
    build_extension(ARGUMENTS, tmp_path)
    got = run_importing(reported(BAD_ARGUMENTS) + "print(mod.total([5]))\n", tmp_path)
    assert got.stdout.splitlines() == [
        "TypeError total() argument 'xs' must be list[int], not tuple",
        "TypeError total() argument 'xs' item 1 must be int, not str",
        "TypeError grid_sum() argument 'g' item 1 item 1 must be int, not str",
        "TypeError count() argument 'd' key 2 must be str, not int",
        "TypeError count() argument 'd' value of key 'b' must be list[int], not int",
        "TypeError swap() argument 't' must be tuple[int, str], not tuple of length 1",
        "TypeError swap() argument 't' must be tuple[int, str], not list",
        "TypeError swap() argument 't' item 1 must be str, not int",
        "TypeError first() argument 'xs' must be list[int] | None, not str",
        "TypeError first() argument 'xs' item 0 must be int, not NoneType",
        "TypeError maybe() argument 'n' must be int | None, not str",
        "TypeError lengths() argument 'words' item 2 must be str, not int",
        "TypeError tagged() argument 'tag' must be str, not int",
        "5",
    ]


UNIONS = """from dataclasses import dataclass

from typethon import own


@dataclass
class Point:
    x: int


def describe(v: int | str | list[int]) -> str:
    if isinstance(v, int):
        return f"int {v}"
    if isinstance(v, str):
        return f"str {v}"
    return f"list {len(v)}"


def either(flag: bool) -> int | str:
    if flag:
        return 1
    return "one"


def where(p: own[Point | str | None]) -> Point | str | None:
    return p


def keyed(d: dict[int | str, float]) -> list[int | str]:
    return [k for k in d]
"""

UNION_CALLS = """import mod

print(mod.describe(3), mod.describe("a"), mod.describe([1, 2]), mod.either(True), mod.either(False))
print(mod.where(mod.Point(2)), mod.where("s"), mod.where(None), mod.keyed({1: 1.0, "b": 2.0}))
"""


def test_a_union_passes_each_of_its_types_both_ways(tmp_path: Path) -> None:
    got, want = both(tmp_path, UNIONS, UNION_CALLS)
    assert got == want


def test_a_value_of_no_union_type_raises_type_error_naming_the_union(tmp_path: Path) -> None:
    build_extension(UNIONS, tmp_path)
    got = run_importing(reported(["mod.describe(1.5)", "mod.describe([1, 'a'])", "mod.where(1)"]), tmp_path)
    assert got.stdout.splitlines() == [
        "TypeError describe() argument 'v' must be int | list[int] | str, not float",
        "TypeError describe() argument 'v' item 1 must be int, not str",
        "TypeError where() argument 'p' must be Point | str | None, not int",
    ]


VAR_TUPLES = """def doubled(t: tuple[int, ...]) -> tuple[int, ...]:
    return tuple(x * 2 for x in t)


def named(groups: dict[tuple[str, ...], int]) -> list[tuple[str, ...]]:
    return [k for k in groups if groups[k] > 0]
"""


def test_a_tuple_of_any_length_crosses_the_module_boundary_both_ways(tmp_path: Path) -> None:
    calls = 'import mod\n\nprint(mod.doubled((1, 2, 3)), mod.doubled(()), mod.named({("a", "b"): 1, (): 0}))\n'
    got, want = both(tmp_path, VAR_TUPLES, calls)
    assert got == want
    build_extension(VAR_TUPLES, tmp_path)
    got = run_importing(reported(["mod.doubled([1, 2])", "mod.doubled((1, 'a'))"]), tmp_path)
    assert got.stdout.splitlines() == [
        "TypeError doubled() argument 't' must be tuple[int, ...], not list",
        "TypeError doubled() argument 't' item 1 must be int, not str",
    ]


STAR_ARGS = """def joined(first: str, *rest: str, sep: str = ", ") -> str:
    parts = [first]
    for r in rest:
        parts.append(r)
    return sep.join(parts)


def scaled(*values: float, factor: float) -> list[float]:
    return [v * factor for v in values]


def keyed(name: str, *, upper: bool = False) -> str:
    return name.upper() if upper else name
"""


def test_star_args_and_keyword_only_parameters_bind_as_in_cpython(tmp_path: Path) -> None:
    calls = (
        "import mod\n\n"
        "print(mod.joined('a'), mod.joined('a', 'b', 'c', sep='-'), mod.scaled(1.0, 2.5, factor=2.0))\n"
        "print(mod.scaled(factor=1.0), mod.keyed('x'), mod.keyed('x', upper=True))\n"
        "import inspect\n"
        "sigs = [inspect.signature(f) for f in (mod.joined, mod.scaled, mod.keyed)]\n"
        "print(*([(p.name, p.kind.name, p.default) for p in s.parameters.values()] for s in sigs))\n"
    )
    got, want = both(tmp_path, STAR_ARGS, calls)
    assert got == want
    build_extension(STAR_ARGS, tmp_path)
    errors = ["mod.joined()", "mod.joined('a', 1)", "mod.scaled(1.0)", "mod.keyed('x', True)"]
    errors.append("mod.joined('a', rest=1)")
    got = run_importing(reported(errors), tmp_path)
    assert got.stdout.splitlines() == [
        "TypeError joined() missing 1 required positional argument: 'first'",
        "TypeError joined() argument 'rest' item 0 must be str, not int",
        "TypeError scaled() missing 1 required keyword-only argument: 'factor'",
        "TypeError keyed() takes 1 positional argument but 2 were given",
        "TypeError joined() got an unexpected keyword argument 'rest'",
    ]


RECORDS = """from typing import NamedTuple


class Point(NamedTuple):
    x: int
    y: int = 0


class Entry(NamedTuple):
    name: str
    at: Point


def moved(p: Point, dx: int) -> Point:
    return Point(p.x + dx, p.y)


def entries(points: list[Point]) -> list[Entry]:
    return [Entry(str(i), p) for i, p in enumerate(points)]


def either(v: Point | str) -> str:
    return "point" if isinstance(v, Point) else v
"""


def test_a_named_tuple_crosses_the_module_boundary_as_a_python_named_tuple(tmp_path: Path) -> None:
    calls = (
        "import mod\n\n"
        "p = mod.moved(mod.Point(1, 2), 3)\n"
        "print(p, type(p).__name__, p._fields, p == (4, 2), mod.Point(7))\n"
        "print(mod.entries([mod.Point(1), mod.Point(2, 3)]), mod.either(mod.Point(0)), mod.either('s'))\n"
    )
    got, want = both(tmp_path, RECORDS, calls)
    assert got == want
    build_extension(RECORDS, tmp_path)
    got = run_importing(reported(["mod.moved((1,), 2)", "mod.either((1, 2))"]), tmp_path)
    assert got.stdout.splitlines() == [
        "TypeError moved() argument 'p' must be Point, not tuple",
        "TypeError either() argument 'v' must be Point | str, not tuple",
    ]


SETS = """def evens(s: set[int]) -> set[int]:
    return {x for x in s if x % 2 == 0}


def merged(a: set[int], b: list[int]) -> set[int]:
    out = a | {-1, -2}
    out.update(b)
    return out


def words(text: str) -> set[str]:
    return set(text.split())


def known(s: set[str], w: str) -> bool:
    return w in s


def thinned(s: set[int]) -> set[int]:
    out = s.copy()
    for x in range(-20, 40, 4):
        out.discard(x)
    out.add(77)
    return out
"""

SET_CALLS = """import mod

print(mod.evens({1, 2, 3, 4, 100, -6}), mod.evens(set()), mod.merged({5, 1 << 40}, [9, 9, 3]))
print(mod.merged({7, 8}, []), sorted(mod.words("b a c a")), mod.known({"x", "y"}, "y"))
s = set(range(-20, 40))
for i in range(0, 40, 3):
    s.discard(i)
print(mod.evens(s), mod.thinned(s))
r = mod.thinned(s)
r.add(1000)
r.discard(5)
print(r, len(r), 5 in r, 7 in r, r.pop(), r.pop(), r, r == mod.thinned(r), r - mod.thinned(r))
"""


def test_a_function_takes_and_returns_sets(tmp_path: Path) -> None:
    got, want = both(tmp_path, SETS, SET_CALLS)
    assert got == want
    build_extension(SETS, tmp_path)
    bad = ["mod.evens([1])", "mod.evens(frozenset({1}))", "mod.evens({1, 2.5})", "mod.known({3}, 'a')"]
    got = run_importing(reported(bad), tmp_path)
    assert got.stdout.splitlines() == [
        "TypeError evens() argument 's' must be set[int], not list",
        "TypeError evens() argument 's' must be set[int], not frozenset",
        "TypeError evens() argument 's' item 1 must be int, not float",
        "TypeError known() argument 's' item 0 must be str, not int",
    ]


FROZEN_SETS = """def evens(s: frozenset[int]) -> frozenset[int]:
    return frozenset(x for x in s if x % 2 == 0)


def merged(a: frozenset[int], b: list[int]) -> frozenset[int]:
    return a | frozenset(b)


def known(s: frozenset[str], w: str) -> bool:
    return w in s


def groups(words: list[str]) -> dict[frozenset[str], int]:
    out: dict[frozenset[str], int] = {}
    for w in words:
        key = frozenset(w)
        out[key] = out.get(key, 0) + 1
    return out
"""

FROZEN_SET_CALLS = """import mod

print(sorted(mod.evens(frozenset({1, 2, 3, 4, 100, -6}))), mod.evens(frozenset()))
print(mod.merged(frozenset({5, 1 << 40}), [9, 9, 3]))
print(type(mod.evens(frozenset({2}))).__name__, mod.known(frozenset({"x", "y"}), "y"), mod.known(frozenset(), "y"))
print(sorted(map(sorted, mod.groups(["ab", "ba", "c", "abc"]))), sorted(mod.groups(["ab", "ba", "c"]).values()))
"""


def test_a_function_takes_and_returns_frozensets(tmp_path: Path) -> None:
    got, want = both(tmp_path, FROZEN_SETS, FROZEN_SET_CALLS)
    assert got == want
    build_extension(FROZEN_SETS, tmp_path)
    bad = ["mod.evens({1})", "mod.evens([1])", "mod.known(frozenset({3}), 'a')"]
    got = run_importing(reported(bad), tmp_path)
    assert got.stdout.splitlines() == [
        "TypeError evens() argument 's' must be frozenset[int], not set",
        "TypeError evens() argument 's' must be frozenset[int], not list",
        "TypeError known() argument 's' item 0 must be str, not int",
    ]


TUPLE_KEYS = """def reachable(walls: set[tuple[int, int]], size: int) -> set[tuple[int, int]]:
    seen = {(0, 0)}
    todo = [(0, 0)]
    while todo:
        x, y = todo.pop()
        for p in [(x + 1, y), (x, y + 1)]:
            if p[0] < size and p[1] < size and p not in walls and p not in seen:
                seen.add(p)
                todo.append(p)
    return seen


def counts(pairs: list[tuple[str, int]]) -> dict[tuple[str, int], int]:
    out: dict[tuple[str, int], int] = {}
    for p in pairs:
        out[p] = out.get(p, 0) + 1
    return out


def weight(d: dict[tuple[int, int], int], x: int, y: int) -> int:
    return d[(x, y)]


def tagged(s: set[tuple[str, bool]]) -> int:
    return len(s) * 2 + (1 if ("a", True) in s else 0)
"""

TUPLE_KEY_CALLS = """import mod

print(mod.reachable({(1, 1), (0, 2), (5, 5)}, 4), mod.reachable(set(), 2))
print(mod.counts([("a", 1), ("b", 2), ("a", 1)]), mod.weight({(1, 2): 5, (2, 1): 6}, 2, 1))
print(mod.tagged({("a", True), ("b", False)}), mod.tagged(set()))
try:
    mod.weight({(1, 2): 5}, 3, -4)
except KeyError as e:
    print(type(e).__name__, e, e.args[0] == (3, -4), type(e.args[0]).__name__)
"""


def test_tuple_keys_cross_the_module_boundary(tmp_path: Path) -> None:
    got, want = both(tmp_path, TUPLE_KEYS, TUPLE_KEY_CALLS)
    assert got == want
    build_extension(TUPLE_KEYS, tmp_path)
    bad = ["mod.reachable({(1, 'a')}, 3)", "mod.reachable({(1, 2, 3)}, 3)", "mod.weight({(1,): 2}, 1, 1)"]
    got = run_importing(reported(bad), tmp_path)
    assert got.stdout.splitlines() == [
        "TypeError reachable() argument 'walls' item 0 item 1 must be int, not str",
        "TypeError reachable() argument 'walls' item 0 must be tuple[int, int], not tuple of length 3",
        "TypeError weight() argument 'd' key (1,) must be tuple[int, int], not tuple of length 1",
    ]


SUBCLASSES = """def total(xs: list[float]) -> float:
    t = 0.0
    for x in xs:
        t += x
    return t


def width(d: dict[int, str]) -> int:
    return len(d)


def size(s: set[int]) -> int:
    return len(s)


def names(s: set[str]) -> int:
    return len(s)
"""

SUBCLASS_TYPES = """class Clears(int):
    def __float__(self) -> float:
        xs.clear()
        return 99.0


class Odd(int):
    def __hash__(self) -> int:
        return 7


class Word(str):
    made = 0

    def __hash__(self) -> int:
        Word.made += 1
        return Word.made


"""


def test_a_subclass_converts_without_running_python_code_and_never_loses_an_entry(tmp_path: Path) -> None:
    build_extension(SUBCLASSES, tmp_path)
    calls = ["mod.width({Odd(3): 'a', 3: 'b'})", "mod.size({Odd(3), 5})", "mod.names({Word('a'), Word('a')})"]
    floats = "xs = [Clears(1)] + [2.5] * 100\nprint(mod.total(xs), len(xs))\n"
    got = run_importing(SUBCLASS_TYPES + reported(calls) + floats, tmp_path)
    assert (got.returncode, got.stderr) == (0, "")
    assert got.stdout.splitlines() == [
        "TypeError width() argument 'd' key 3 must be int, not int equal to another key",
        "TypeError size() argument 's' item 1 must be int, not Odd with its own __hash__",
        "TypeError names() argument 's' item 1 must be str, not Word equal to another item",
        "251.0 101",
    ]


def test_all_lists_the_functions_python_can_call(tmp_path: Path) -> None:
    module = "def total(xs: list[int]) -> int:\n    return sum(xs)\n\n\n"
    module += 'def report(n: int) -> int:\n    return total([n, n])\n\n\n__all__ = ["report"]\n'
    build_extension(module, tmp_path)
    got = run_importing(reported(["mod.total([1])"]) + "print(mod.report(4))\n", tmp_path)
    assert got.stdout == "AttributeError module 'mod' has no attribute 'total'\n8\n"


PROGRAM_ONLY = (
    "argparse_",
    "branch_borrow_or_own",
    "module_table_filled_later",
    "params_from_calls",
    "random_of_objects",
    "borrowed_into_constructor",
    "changed_globals",
    "class_attributes_assigned",
    "constructor_reads_values",
    "decorators_arguments",
    "lending_",
    "global_rebound",
    "index_checks_alias",
    "library_functools_operator",
    "library_lru_cache",
    "program_without_main",
    "return_inferred",
    "returned_view",
    "sqlite_",
    "sqlmodel_",
)
CALLABLE = [p for p in PROGRAMS if "asyncio.run(" not in p.read_text() and not p.stem.startswith(PROGRAM_ONLY)]


@pytest.mark.parametrize("path", CALLABLE, ids=lambda p: p.stem)
def test_a_program_imported_as_a_module_prints_what_it_prints_as_a_program(path: Path, tmp_path: Path) -> None:
    got = run_as_module(path, tmp_path)
    assert (got.returncode, got.stderr) == (0, "")
    assert got.stdout == expected_output(path)


WRITER = """from dataclasses import dataclass

from typethon import inout


@dataclass
class Box:
    n: int


def grow(box: inout[Box]) -> None:
    print("grow")
    box.n += 1


def boom(n: int) -> int:
    print("boom")
    return 1 // n


def add(a: int, b: int) -> int:
    return a + b
"""

FAILED_WRITE = """import sys, mod


class Broken:
    def write(self, text):
        raise BrokenPipeError("pipe")


box = mod.Box(0)
sys.stdout = Broken()
try:
    mod.grow(box)
except BrokenPipeError as e:
    sys.stdout = sys.__stdout__
    print(type(e).__name__, e, box.n)
"""


def test_a_failed_print_raises_where_it_prints_and_stops_the_call(tmp_path: Path) -> None:
    got, want = both(tmp_path, WRITER, FAILED_WRITE)
    assert got == want == "BrokenPipeError pipe 0\n"


CALL_WHILE_WRITING = """import sys, threading, mod

seen = []
writing, added = threading.Event(), threading.Event()


class Out:
    def write(self, text):
        if threading.current_thread().name == "other":
            writing.set()
            added.wait(10)
        else:
            seen.append(("nested", mod.add(1, 2)))
        return len(text)


def other():
    try:
        mod.boom(0)
    except ZeroDivisionError:
        seen.append(("other", "ZeroDivisionError"))


sys.stdout = Out()
try:
    mod.boom(0)
except ZeroDivisionError:
    seen.append(("same", "ZeroDivisionError"))
thread = threading.Thread(target=other, name="other")
thread.start()
writing.wait(10)
seen.append(("main", mod.add(3, 4)))
added.set()
thread.join()
sys.stdout = sys.__stdout__
print(seen)
"""


def test_a_call_made_while_another_call_writes_runs_on_its_own(tmp_path: Path) -> None:
    got, want = both(tmp_path, WRITER, CALL_WHILE_WRITING)
    assert got == want


ITERATED = """from collections.abc import Iterator

__all__ = ["total", "labels"]


def countdown(n: int) -> Iterator[int]:
    while n > 0:
        yield n
        n -= 1


def tagged(tag: str, names: list[str]) -> Iterator[str]:
    for name in names:
        yield f"{tag}:{name}"


def total(n: int) -> int:
    return sum(x for x in countdown(n))


def labels(tag: str, names: list[str]) -> list[str]:
    return list(tagged(tag, names))
"""


def test_a_module_runs_its_own_generators_behind_the_functions_python_calls(tmp_path: Path) -> None:
    calls = "import mod\n\nprint(mod.total(4), mod.labels('t', ['a', 'b']), mod.labels('x', []))\n"
    got, want = both(tmp_path, ITERATED, calls)
    assert got == want


LENT = """from collections.abc import Callable

__all__ = ["doubled"]


def apply(f: Callable[[int], int], x: int) -> int:
    return f(x)


def doubled(xs: list[int]) -> list[int]:
    factor = 2

    def scale(n: int) -> int:
        return n * factor

    return [apply(scale, x) for x in xs] + [apply(lambda n: n - factor, x) for x in xs]
"""


def test_a_module_passes_its_own_functions_as_values_behind_the_functions_python_calls(tmp_path: Path) -> None:
    got, want = both(tmp_path, LENT, "import mod\n\nprint(mod.doubled([1, 2]), mod.doubled([]))\n")
    assert got == want


GENERIC = """from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Generic, TypeVar

__all__ = ["largest", "names"]

T = TypeVar("T")


@dataclass
class Tally(Generic[T]):
    best: T
    seen: int


def best(xs: Sequence[T], better: Callable[[T, T], bool]) -> T:
    out = xs[0]
    for x in xs:
        if better(x, out):
            out = x
    return out


def largest(xs: list[int]) -> int:
    return best(xs, lambda a, b: a > b)


def names(xs: list[str]) -> str:
    tally = Tally(best(xs, lambda a, b: len(a) > len(b)), len(xs))
    return f"{tally.best}/{tally.seen}"
"""


def test_a_module_compiles_a_copy_of_a_generic_helper_and_class_for_each_type_it_uses(tmp_path: Path) -> None:
    got, want = both(tmp_path, GENERIC, "import mod\n\nprint(mod.largest([3, 9, 2]), mod.names(['a', 'ccc', 'bb']))\n")
    assert got == want


OPTIONS = """from dataclasses import dataclass, field
from typing import Self

from typethon import inout


@dataclass(frozen=True)
class Point:
    x: int
    y: int = 0


@dataclass
class Rect:
    width: int
    height: int
    area: int = 0
    name: str = field(default="r", kw_only=True)

    def __post_init__(self: inout[Self]) -> None:
        self.area = self.width * self.height


def moved(p: Point, dx: int) -> Point:
    return Point(p.x + dx, p.y)


def grow(r: Rect) -> Rect:
    return Rect(r.width + 1, r.height + 1, name=r.name)
"""

OPTION_CALLS = """import dataclasses

import mod

p = mod.Point(1)
print(p, mod.moved(p, 2), hash(p) == hash(mod.Point(1)), {p: 1}[mod.Point(1, 0)])
try:
    p.x = 3
except AttributeError as e:
    print(type(e).__name__ in ("AttributeError", "FrozenInstanceError"))
r = mod.Rect(2, 3, name="n")
print(r, mod.grow(r), mod.Rect(1, 1, 5))
try:
    mod.Rect(1, 2, 3, "x")
except TypeError:
    print("TypeError")
print([f.name for f in dataclasses.fields(mod.Rect)], mod.Rect.__match_args__)
"""


def test_a_frozen_and_a_keyword_only_dataclass_behave_to_python_as_they_do_in_cpython(tmp_path: Path) -> None:
    got, want = both(tmp_path, OPTIONS, OPTION_CALLS)
    assert got == want


MODULE_VALUES = """import math

RATES: dict[str, float] = {"a": 1.5, "b": math.sqrt(4)}
NAMES = [n.upper() for n in RATES]


def rate(name: str) -> float:
    return RATES[name]


def names() -> list[str]:
    return NAMES.copy()
"""


def test_a_module_level_value_is_built_when_python_imports_the_module(tmp_path: Path) -> None:
    calls = "import mod\nprint(mod.rate('b'), mod.names(), mod.names() is mod.names())\nmod.names().append('x')\n"
    got, want = both(tmp_path, MODULE_VALUES, calls + "print(mod.names())\n")
    assert got == want


def test_an_initializer_that_raises_stops_the_import(tmp_path: Path) -> None:
    calls = "try:\n    import mod\nexcept KeyError as e:\n    print(type(e).__name__, e)\n"
    got, want = both(tmp_path, 'RATES = {"a": 1}\nFIRST = RATES["b"]\n\n\ndef f() -> int:\n    return FIRST\n', calls)
    assert got == want
