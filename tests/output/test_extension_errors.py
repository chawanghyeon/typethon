import sys
from pathlib import Path

import pytest
from support.native import both, build_extension, module_output, reported, run_importing

RAISES = """def check(n: int) -> int:
    if n < 0:
        raise ValueError(f"negative: {n}")
    if n == 0:
        raise ZeroDivisionError
    if n == 1:
        raise KeyError("one")
    if n == 2:
        raise RuntimeError()
    return n


def first(xs: list[int] | None) -> int:
    if xs is None:
        raise TypeError("no list")
    return xs[0]


def never(n: int) -> int:
    raise NotImplementedError("never " + str(n))
"""

RAISE_CALLS = """import mod

for call in (lambda: mod.check(-5), lambda: mod.check(0), lambda: mod.check(1), lambda: mod.check(2),
             lambda: mod.first(None), lambda: mod.never(3)):
    try:
        call()
    except Exception as e:
        print(type(e).__name__, repr(e.args), str(e))
print(mod.check(7), mod.first([4]))
"""


def test_a_raise_reaches_python_as_the_exception_cpython_raises(tmp_path: Path) -> None:
    got, want = both(tmp_path, RAISES, RAISE_CALLS)
    assert got == want


USER_EXCEPTIONS = """class ParseError(ValueError):
    pass


class EmptyError(ParseError):
    pass


class Missing(KeyError):
    pass


class _Hidden(RuntimeError):
    pass


def parse(s: str) -> int:
    if s == "":
        raise EmptyError("empty input")
    if s == "?":
        raise ParseError
    if s == "!":
        raise Missing(s)
    if s == "_":
        raise _Hidden("hidden")
    return int(s)
"""

USER_EXCEPTION_CALLS = """import mod

for s in ["", "?", "!", "_", "x"]:
    try:
        mod.parse(s)
    except ValueError as e:
        print("ValueError", type(e).__name__, type(e).__module__, repr(e.args), isinstance(e, mod.ParseError))
    except LookupError as e:
        print("LookupError", type(e).__name__, repr(e.args), str(e))
    except Exception as e:
        print("Exception", type(e).__name__, type(e).__mro__[1].__name__, repr(e.args))
print(mod.parse("12"), issubclass(mod.EmptyError, mod.ParseError), mod.ParseError.__qualname__, mod.Missing)
"""


def test_a_user_exception_is_a_python_exception_type_of_the_module(tmp_path: Path) -> None:
    got, want = both(tmp_path, USER_EXCEPTIONS, USER_EXCEPTION_CALLS)
    assert got == want


CATCHES = """class Missing(LookupError):
    pass


def get(table: dict[str, int], key: str) -> int:
    try:
        return table[key]
    except KeyError:
        return -1


def pick(xs: list[int], i: int) -> int:
    try:
        return xs[i] // xs[0]
    except ZeroDivisionError:
        raise ArithmeticError("first is zero")  # noqa: B904


def find(xs: list[str], s: str) -> int:
    for i in range(len(xs)):
        if xs[i] == s:
            return i
    raise Missing(s)
"""

CATCH_CALLS = """import mod

print(mod.get({"a": 1}, "a"), mod.get({"a": 1}, "b"))
for call in (lambda: mod.pick([0, 1], 1), lambda: mod.pick([1], 4), lambda: mod.find(["a"], "z")):
    try:
        call()
    except LookupError as e:
        print("lookup", type(e).__name__, e.args)
    except ArithmeticError as e:
        print("arithmetic", type(e).__name__, e.args)
print(mod.find(["a", "z"], "z"), issubclass(mod.Missing, LookupError))
"""


def test_a_caught_exception_stays_inside_and_an_uncaught_one_reaches_python(tmp_path: Path) -> None:
    got, want = both(tmp_path, CATCHES, CATCH_CALLS)
    assert got == want


RERAISES = """def checked(s: str) -> int:
    try:
        return int(s)
    except ValueError:
        print("bad", s)
        raise


def keyed(table: dict[str, int], k: str) -> int:
    try:
        return table[k]
    except KeyError as e:
        print("missing", e)
        raise e
"""

RERAISE_CALLS = """import mod

for call in (lambda: mod.checked("x"), lambda: mod.keyed({"a": 1}, "b"), lambda: mod.checked("")):
    try:
        call()
    except Exception as e:
        print(type(e).__name__, e.args)
print(mod.checked("4"), mod.keyed({"a": 1}, "a"))
"""


def test_a_reraised_exception_reaches_python_as_it_was_raised(tmp_path: Path) -> None:
    got, want = both(tmp_path, RERAISES, RERAISE_CALLS)
    assert got == want


def test_sorting_a_nan_raises_value_error(tmp_path: Path) -> None:
    build_extension("def order(xs: list[float]) -> list[float]:\n    return sorted(xs)\n", tmp_path)
    caller = "import mod\n\ntry:\n    mod.order([1.0, float('nan')])\nexcept ValueError as e:\n    print(e)\n"
    caller += "print(mod.order([2.0, -0.0, 0.0]))\n"
    got = run_importing(caller, tmp_path)
    assert (got.stdout, got.stderr) == ("a sort key is nan, which has no order\n[-0.0, 0.0, 2.0]\n", "")


PANICS = """def parse(s: str) -> int:
    return int(s)


def lookup(key: str) -> int:
    d = {"a": 1}
    return d[key]


def count(n: int) -> int:
    d = {1: 2}
    return d[n]


def flag(b: bool) -> int:
    d = {True: 1}
    return d[b]


def positive(n: int) -> int:
    assert n > 0
    return n


def code(s: str) -> int:
    words = [str(s), s + s]
    return ord(words[1])


def char(n: int) -> str:
    return chr(n)


def at(n: int) -> int:
    xs = [1, 2]
    return xs[n]


def put(n: int) -> int:
    grid = [[1], [2]]
    grid[0][n] = 5
    return grid[0][0]


def letter(s: str, n: int) -> str:
    return s[n]


def popped(n: int) -> int:
    xs = [1]
    return xs.pop(n)


def swapped(n: int) -> int:
    xs = [1, 2]
    xs[0], xs[n] = xs[n], xs[0]
    return xs[0]
"""

PANIC_CALLS = [
    "mod.parse('abc')",
    "mod.parse('é' * 300)",
    "mod.lookup('b')",
    "mod.lookup('it\\'s')",
    "mod.count(5)",
    "mod.flag(False)",
    "mod.positive(0)",
    "mod.code('x')",
    "mod.char(-1)",
    "mod.at(-3)",
    "mod.put(1)",
    "mod.letter('ab', 2)",
    "mod.popped(1)",
    "mod.swapped(2)",
]


def test_a_panic_raises_the_exception_cpython_raises_and_the_module_keeps_working(tmp_path: Path) -> None:
    caller = reported(PANIC_CALLS)
    caller += "print(mod.parse('12'), mod.char(97), mod.at(-1), mod.letter('ab', -1), mod.popped(0), mod.swapped(1))\n"
    got, want = both(tmp_path, PANICS, caller)
    assert [line.split()[0] for line in got.splitlines()] == [line.split()[0] for line in want.splitlines()]
    assert got.splitlines() == [
        "ValueError invalid literal for int() with base 10: 'abc'",
        "ValueError invalid literal for int() with base 10: '" + "é" * 199,
        "KeyError 'b'",
        'KeyError "it\'s"',
        "KeyError 5",
        "KeyError False",
        "AssertionError assertion failed: n > 0",
        "TypeError ord() expected a character, but string of length 2 found",
        "ValueError chr() arg not in range(0x110000)",
        "IndexError list index out of range",
        "IndexError list assignment index out of range",
        "IndexError string index out of range",
        "IndexError pop index out of range",
        "IndexError list index out of range",
        "12 a 2 b 1 2",
    ]


ARITHMETIC = """def add(a: int, b: int) -> int:
    return a + b


def scaled(a: int, b: int) -> int:
    words = ["x", str(a)]
    a *= b
    return a + len(words)


def floor(a: int, b: int) -> int:
    return a // b


def rest(a: int, b: int) -> int:
    return a % b


def ratio(a: int, b: int) -> float:
    return a / b


def shifted(a: int, n: int) -> int:
    return a << n


def negated(a: int) -> int:
    return -a


def total(a: int, b: int) -> int:
    return sum([a, b]) + abs(a) + divmod(a, b)[0]
"""

ZERO_DIVISIONS = ["mod.floor(1, 0)", "mod.rest(1, 0)", "mod.ratio(1, 0)", "mod.shifted(1, -1)", "mod.total(1, 0)"]
TOO_BIG = 9223372036854775807
OVERFLOWS = [
    f"mod.add({TOO_BIG}, 1)",
    f"mod.scaled({TOO_BIG}, 2)",
    f"mod.floor(-{TOO_BIG} - 1, -1)",
    "mod.shifted(1, 63)",
    f"mod.negated(-{TOO_BIG} - 1)",
    f"mod.total({TOO_BIG}, 1)",
    f"mod.total(-{TOO_BIG} - 1, 1)",
]


def test_integer_arithmetic_raises_what_cpython_raises_and_overflow_error_outside_64_bits(tmp_path: Path) -> None:
    got, want = both(tmp_path, ARITHMETIC, reported(ZERO_DIVISIONS) + "print(mod.add(2, 3))\n")
    assert got == want
    build_extension(ARITHMETIC, tmp_path)
    overflowed = run_importing(reported(OVERFLOWS), tmp_path)
    assert overflowed.stdout == "OverflowError integer result does not fit in 64 bits\n" * len(OVERFLOWS)


RECURSIVE = """def down(n: int, label: str) -> int:
    words = [str(label), str(n)]
    return down(n + 1, label) + len(words)


def depth(n: int) -> int:
    if n == 0:
        return 0
    return depth(n - 1) + 1
"""


def test_unbounded_recursion_raises_recursion_error_and_the_module_keeps_working(tmp_path: Path) -> None:
    caller = reported(["mod.down(0, 'x')"]) + "print(mod.depth(10000))\n"
    got = module_output(RECURSIVE, caller, tmp_path)
    assert got == "RecursionError maximum recursion depth exceeded\n10000\n"


CHAINED = """from __future__ import annotations

import copy
from dataclasses import dataclass


@dataclass
class Node:
    next: Node | None
    value: int


def chain(n: int) -> Node:
    head: Node | None = None
    for i in range(n):
        head = Node(head, i)
    return Node(head, n)


def dropped(n: int) -> int:
    made = chain(n)
    return made.value


def copied(n: int) -> int:
    made = chain(n)
    twin = copy.deepcopy(made)
    return twin.value


def same(n: int) -> bool:
    a, b = chain(n), chain(n)
    return a == b
"""


def test_a_long_chain_is_freed_and_its_copy_and_comparison_raise_recursion_error(tmp_path: Path) -> None:
    caller = reported(["mod.chain(1000000)", "mod.copied(1000000)", "mod.same(1000000)"])
    caller += "print(mod.dropped(1000000), mod.copied(9), mod.same(9), mod.chain(1))\n"
    got = module_output(CHAINED, caller, tmp_path)
    printed = "1000000 9 True Node(next=Node(next=None, value=0), value=1)\n"
    assert got == "RecursionError maximum recursion depth exceeded\n" * 3 + printed


SIZED = """def texts(n: int) -> str:
    return "ab" * n


def rows(n: int) -> list[int]:
    return [0] * n


def padded(n: int) -> str:
    return "x".ljust(n)
"""

SIZED_CALLS = """import mod

for call in (lambda: mod.texts(2**46), lambda: mod.rows(2**44), lambda: mod.padded(2**47)):
    try:
        call()
    except MemoryError:
        print("MemoryError")
print(mod.texts(2), mod.rows(2), mod.padded(1))
"""


def test_a_size_the_system_refuses_raises_memory_error_and_the_module_keeps_working(tmp_path: Path) -> None:
    build_extension(SIZED, tmp_path)
    got = run_importing(SIZED_CALLS, tmp_path)
    assert (got.returncode, got.stdout) == (0, "MemoryError\n" * 3 + "abab [0, 0] x\n")


GROWN = """def items(n: int) -> int:
    xs: list[int] = []
    for i in range(n):
        xs.append(i)
    return len(xs)


def text(n: int) -> int:
    s = ""
    for _ in range(n):
        s += "0123456789"
    return len(s)


def table(n: int) -> int:
    d: dict[int, int] = {}
    for i in range(n):
        d[i] = i
    return len(d)
"""

GROWN_CALLS = """import resource

import mod

resource.setrlimit(resource.RLIMIT_AS, (1 << 29, 1 << 29))
for grow in (mod.items, mod.text, mod.table):
    try:
        grow(10**12)
    except MemoryError:
        print("MemoryError", grow(3))
"""


@pytest.mark.skipif(sys.platform != "linux", reason="only Linux enforces RLIMIT_AS")
def test_growing_past_the_memory_raises_memory_error_and_the_module_keeps_working(tmp_path: Path) -> None:
    build_extension(GROWN, tmp_path)
    got = run_importing(GROWN_CALLS, tmp_path)
    assert (got.returncode, got.stdout) == (0, "MemoryError 3\nMemoryError 30\nMemoryError 3\n")
