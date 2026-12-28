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


FIELDS = """from dataclasses import dataclass
from typing import Self

from typethon import inout, own


@dataclass
class Place:
    line: int
    column: int


class PatternError(ValueError):
    def __init__(self, message: str, position: int) -> None:
        super().__init__(f"{message} at {position}")
        self.message: str = message
        self.position: int = position

    @property
    def doubled(self) -> int:
        return self.position * 2

    def shown(self, mark: str = "^") -> str:
        return " " * self.position + mark

    def move(self: inout[Self], by: int) -> None:
        self.position += by


class GroupError(PatternError):
    def __init__(self, group: str, place: own[Place]) -> None:
        super().__init__("no group " + group, place.column)
        self.group: str = group
        self.place: Place = place

    def __str__(self) -> str:
        return f"{self.group}: line {self.place.line}"


class QuietError(PatternError):
    pass


class UnitError(Exception):
    def __init__(self, unit: str, known: own[list[str]]) -> None:
        self.unit: str = unit
        self.known: list[str] = known


class CodeError(RuntimeError):
    def __init__(self, code: int) -> None:
        super().__init__(code)
        self.code: int = code


class PairError(LookupError):
    def __init__(self, a: str, b: float) -> None:
        super().__init__(a, b)
        self.a: str = a


class _Hidden(UnitError):
    def __init__(self, unit: str) -> None:
        super().__init__(unit, ["m", "s"])
        self.depth: int = 3


def fail(kind: str) -> int:
    if kind == "pattern":
        raise PatternError("bad group", 3)
    if kind == "group":
        raise GroupError("g", Place(2, 5))
    if kind == "quiet":
        raise QuietError("quiet", 1)
    if kind == "unit":
        raise UnitError("ft", ["m"])
    if kind == "code":
        raise CodeError(7)
    if kind == "pair":
        raise PairError("a'b", 1.5)
    if kind == "hidden":
        raise _Hidden("ft")
    try:
        raise PatternError("inside", 9)
    except PatternError as e:
        return e.position
"""

FIELD_CALLS = """import mod

for kind in ("pattern", "group", "quiet", "unit", "code", "pair", "hidden", "none"):
    try:
        print(mod.fail(kind))
    except Exception as e:
        print(type(e).__name__, type(e).__mro__[1].__name__, repr(e.args), str(e), repr(e))
        print(sorted((k, repr(v)) for k, v in vars(e).items()))
        if isinstance(e, mod.PatternError):
            print(e.message, e.position, e.doubled, [e.shown()], [e.shown(mark="!")])
            e.move(2)
            print(e.position, e.doubled, e.args)
            e.position = 40
            print(e.doubled)
try:
    mod.fail("group")
except ValueError as e:
    print(e.place, e.place.line, e.group)
print(issubclass(mod.GroupError, mod.PatternError), issubclass(mod.UnitError, ValueError))

made = mod.PatternError("made", position=4)
print(made.message, made.position, made.args, made, made.shown("#"))
print(mod.GroupError("h", mod.Place(1, 2)), mod.GroupError("h", mod.Place(1, 2)).args, mod.CodeError(3).args)
print(mod.UnitError("x", ["y"]).args, mod.UnitError("x", ["y"]).known, mod.QuietError("q", 1).message)


class Local(mod.PatternError):
    def __init__(self):
        super().__init__("local", 8)


try:
    raise Local()
except mod.PatternError as e:
    print(type(e).__name__, e, e.position, e.doubled)
for call in (lambda: mod.PatternError("a"), lambda: mod.PatternError("a", 1, 2), lambda: mod.PatternError("a", at=1)):
    try:
        call()
    except TypeError as e:
        print("TypeError")
"""


def test_an_exception_reaches_python_with_its_fields_methods_args_and_text(tmp_path: Path) -> None:
    got, want = both(tmp_path, FIELDS, FIELD_CALLS)
    assert got == want


PRIVATE_SHAPE = """from collections.abc import Callable


class _Stop(Exception):
    def __init__(self, reason: str, ends: Callable[[int], int]) -> None:
        super().__init__(reason)
        self.reason: str = reason
        self.last: int = ends(1)


def stop(n: int) -> int:
    if n > 0:
        raise _Stop("enough", lambda k: k + n)
    return n
"""


def test_an_exception_python_cannot_name_brings_the_fields_that_cross(tmp_path: Path) -> None:
    caller = """import mod

print(mod.stop(0))
try:
    mod.stop(4)
except Exception as e:
    print(type(e).__name__, e, e.args, e.reason, e.last)
"""
    got, want = both(tmp_path, PRIVATE_SHAPE, caller)
    assert got == want


KEPT_FIELD = """from enum import Enum

unit = "kg"


class _Need(Enum):
    LITTLE = "2.50"


class _Short(Exception):
    def __init__(self, item: str, need: str) -> None:
        super().__init__("short")
        self.item: str = item
        self.need: _Need = _Need(need)

    def __str__(self) -> str:
        return f"{self.item} needs {self.need.value} {unit}"


def rename(name: str) -> None:
    global unit
    unit = name


def order(item: str) -> int:
    raise _Short(item, "2.50")
"""


def test_an_exception_with_a_field_that_stays_inside_keeps_the_text_its_class_gives(tmp_path: Path) -> None:
    caller = """import mod

for name in ("kg", "g"):
    mod.rename(name)
    try:
        mod.order("salt")
    except Exception as e:
        print(type(e).__name__, e, e.item)
"""
    got, want = both(tmp_path, KEPT_FIELD, caller)
    assert got == want


CAUSED = """class Failed(Exception):
    def __init__(self, text: str, step: int) -> None:
        super().__init__(text)
        self.step: int = step


class Plain(Exception):
    pass


def inner(n: int) -> None:
    if n == 0:
        raise Failed("inner", 1)
    if n == 1:
        raise Plain
    if n == 2:
        raise KeyError(7)
    int("x")


def outer(n: int, way: str) -> None:
    try:
        inner(n)
    except Exception as err:
        if way == "from":
            raise Failed("outer", 2) from err
        if way == "none":
            raise Plain("outer") from None
        if way == "made":
            raise ValueError("outer") from Plain("cause")
        if way == "note":
            err.add_note("a note")
            raise
        try:
            raise Plain("second")
        except Plain:
            raise ValueError("third")


def called(f: Callable[[int], int]) -> int:
    try:
        return f(1)
    except ZeroDivisionError as err:
        raise Failed("a callback failed", 3) from err
"""

CAUSED_CALLS = """import mod


def shown(e):
    if e is None:
        return "-"
    parts = [type(e).__name__, str(e.args), str(getattr(e, "step", "")), str(getattr(e, "__notes__", ""))]
    same = e.__cause__ is not None and e.__cause__ is e.__context__
    links = [str(e.__suppress_context__), str(same), shown(e.__cause__), shown(e.__context__)]
    return "<" + " ".join(parts + links) + ">"


def tried(call, *args):
    try:
        call(*args)
    except Exception as e:
        print(shown(e))


for n in range(4):
    for way in ("from", "none", "made", "note", "other"):
        tried(mod.outer, n, way)
        try:
            raise OSError("the caller's")
        except OSError:
            tried(mod.outer, n, way)
tried(mod.called, lambda n: n // 0)
"""


def test_an_exception_reaches_python_with_its_cause_context_and_notes(tmp_path: Path) -> None:
    source = f"from collections.abc import Callable\n\n\n{CAUSED}"
    got, want = both(tmp_path, source, CAUSED_CALLS)
    assert got == want


GROUPS = """from collections.abc import Callable


def fail(n: int) -> None:
    raise ExceptionGroup("several", [ValueError(f"v {n}"), ExceptionGroup("inner", (KeyError("k"),))])


def sorted_out(work: Callable[[], None]) -> list[str]:
    seen: list[str] = []
    try:
        work()
    except* ValueError as eg:
        seen += [str(e) for e in eg.exceptions]
    except* KeyError as eg:
        seen.append(repr(eg))
    return seen


def caught(work: Callable[[], None]) -> str:
    try:
        work()
    except Exception as e:
        return f"{type(e).__name__} {e}"
    return "nothing"
"""

GROUP_USES = """import mod


def outer():
    deep = ExceptionGroup("deep", [ValueError("c"), OSError("d")])
    raise ExceptionGroup("out", [ValueError("a"), KeyError("b"), deep])


def plain():
    raise ValueError("alone")


try:
    mod.fail(3)
except* ValueError as eg:
    print(repr(eg))
except* KeyError as eg:
    print(repr(eg), eg.exceptions[0].message)
print(mod.sorted_out(plain), mod.caught(outer), mod.caught(plain))
try:
    mod.sorted_out(outer)
except ExceptionGroup as e:
    print(repr(e))
"""


def test_an_exception_group_crosses_between_python_and_a_module(tmp_path: Path) -> None:
    got, want = both(tmp_path, GROUPS, GROUP_USES)
    assert got == want


VALUED = """from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from uuid import UUID


class Missed(Exception):
    def __init__(self, name: str, day: date) -> None:
        super().__init__(name, day)
        self.day: date = day


class Absent(LookupError):
    def __init__(self, path: Path, seen: frozenset[int]) -> None:
        super().__init__(path, seen)
        self.path: Path = path


class Out(ValueError):
    def __init__(self, low: float, high: float, at: datetime) -> None:
        super().__init__((low, high), [at], timedelta(days=-1))
        self.low: float = low


class Priced(Exception):
    def __init__(self, price: Decimal, part: Fraction, key: UUID) -> None:
        super().__init__(price, part, {"key": key})
        self.price: Decimal = price


class Named(Exception):
    def __init__(self, name: str, day: str) -> None:
        super().__init__(name, day)
        self.name: str = name


def fail(n: int) -> None:
    if n == 0:
        raise Missed("rent", date(2024, 1, 2))
    if n == 1:
        raise Absent(Path("a/b"), frozenset([1]))
    if n == 2:
        raise Out(float("-inf"), float("nan"), datetime(2024, 1, 2, tzinfo=timezone.utc))
    if n == 3:
        raise Priced(Decimal("1.50"), Fraction(1, 2), UUID("12345678-1234-5678-1234-567812345678"))
    raise Named("date(2024, 1, 2)", "nan")
"""
VALUED_CALLS = """from datetime import date

import mod

for n in range(5):
    try:
        mod.fail(n)
    except Exception as e:
        print(type(e).__name__, [type(a).__name__ for a in e.args], repr(e), str(e))
print(mod.Missed("x", date(2020, 5, 6)).args)
"""


def test_the_args_of_an_exception_are_the_values_it_was_given(tmp_path: Path) -> None:
    got, want = both(tmp_path, VALUED, VALUED_CALLS)
    assert got == want


HANDED_DOWN = """from collections.abc import Iterator
from dataclasses import dataclass, field


class Animal:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def speak(self, times: int) -> str:
        return self.name * times

    def steps(self, n: int) -> Iterator[int]:
        yield n

    @staticmethod
    def kind(n: int) -> int:
        return n


class Dog(Animal):
    def fetch(self) -> str:
        return "ball " + self.name


class Loud:
    def shout(self, word: str) -> str:
        return word.upper()


class Puppy(Dog, Loud):
    def __init__(self, name: str, age: int) -> None:
        super().__init__(name)
        self.age: int = age


@dataclass
class Size:
    w: int


class Small(Size):
    def double(self) -> int:
        return self.w * 2


@dataclass
class Bag:
    name: str
    items: list[int] = field(default_factory=list)


class Sack(Bag):
    def count(self) -> int:
        return len(self.items)


@dataclass
class Wide(Size):
    h: int
"""
WRONG_CALLS = [
    "mod.Dog()",
    "mod.Dog('a', 2)",
    "mod.Puppy('a')",
    "mod.Dog('d').speak()",
    "mod.Dog('d').steps()",
    "mod.Puppy('p', 1).speak(1, times=2)",
    "mod.Puppy('p', 1).fetch(1)",
    "mod.Puppy('p', 1).shout()",
    "mod.Puppy.kind(1, 2)",
    "mod.Small()",
    "mod.Small(1).double(1)",
    "mod.Sack()",
    "mod.Wide(1)",
]


def test_a_wrong_call_of_an_inherited_method_names_the_class_that_defines_it(tmp_path: Path) -> None:
    got, want = both(tmp_path, HANDED_DOWN, reported(WRONG_CALLS))
    assert got == want
