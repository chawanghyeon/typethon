from pathlib import Path

import pytest
from native import GUARD, PROGRAMS, both, build_extension, expected_output, reported, run_importing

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
    build_extension(RECURSIVE, tmp_path)
    caller = reported(["mod.down(0, 'x')"]) + "print(mod.depth(10000))\n"
    got = run_importing(caller, tmp_path)
    assert (got.returncode, got.stderr) == (0, "")
    assert got.stdout == "RecursionError maximum recursion depth exceeded\n10000\n"


def test_all_lists_the_functions_python_can_call(tmp_path: Path) -> None:
    module = "def total(xs: list[int]) -> int:\n    return sum(xs)\n\n\n"
    module += 'def report(n: int) -> int:\n    return total([n, n])\n\n\n__all__ = ["report"]\n'
    build_extension(module, tmp_path)
    got = run_importing(reported(["mod.total([1])"]) + "print(mod.report(4))\n", tmp_path)
    assert got.stdout == "AttributeError module 'mod' has no attribute 'total'\n8\n"


@pytest.mark.parametrize("path", PROGRAMS, ids=lambda p: p.stem)
def test_a_program_imported_as_a_module_prints_what_it_prints_as_a_program(path: Path, tmp_path: Path) -> None:
    guard = '\nif __name__ == "__main__":'
    build_extension(path.read_text().replace(guard, f'\n__all__ = ["main"]\n{guard}'), tmp_path)
    got = run_importing("import mod\n\nmod.main()\n", tmp_path)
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
