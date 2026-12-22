import __future__

import ast
import bisect
import collections
import functools
import heapq
import importlib.util
import itertools
import operator
import statistics
import string
import sys
import textwrap
from collections.abc import Callable, Iterable
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from typethon import driver
from typethon.errors import CompileError, Diagnostics
from typethon.stdlib import MODULES, include_library, provided, read
from typethon.stdlib_forms import specialized

ROOT = Path(__file__).parent.parent
LIBRARY = ROOT / "src" / "typethon" / "library"
ALLOWED = ("collections.abc", "typing", "typethon", "math", "dataclasses", "enum")


def load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"typethon_library_{name}", LIBRARY / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def included(source: str) -> tuple[ast.Module, Diagnostics]:
    tree = ast.parse(source)
    errors = Diagnostics()
    include_library(tree, errors)
    return tree, errors


def refused(source: str) -> str:
    with pytest.raises(CompileError) as info:
        included(source)
    return str(info.value)


def test_every_library_file_is_a_listed_module_and_every_module_has_a_file() -> None:
    assert sorted(p.stem for p in LIBRARY.glob("*.py")) == sorted(MODULES)


def functions(tree: ast.Module) -> list[str]:
    return [n.name for n in tree.body if isinstance(n, ast.FunctionDef)]


def classes_of(tree: ast.Module) -> list[str]:
    return [n.name for n in tree.body if isinstance(n, ast.ClassDef)]


def refuses(calls: Iterable[Callable[[Any], object]], given: tuple[object, ...]) -> None:
    for call in calls:
        for d in given:
            with pytest.raises(KeyError):
                call(d)


@pytest.mark.parametrize("name", MODULES)
def test_each_export_is_defined_once_in_the_file(name: str) -> None:
    source = read(name)
    assert [n for n in source.exports if n not in source.defs] == []
    assert len(set(source.exports)) == len(source.exports)


@pytest.mark.parametrize("name", MODULES)
def test_a_file_holds_imports_and_definitions_only_and_imports_only_what_typethon_has(name: str) -> None:
    tree = ast.parse((LIBRARY / f"{name}.py").read_text())
    kinds = (ast.Import, ast.ImportFrom, ast.Assign, ast.AnnAssign, ast.FunctionDef, ast.ClassDef)
    assert [type(n).__name__ for n in tree.body if not isinstance(n, kinds)] == []
    imported = [n.module for n in tree.body if isinstance(n, ast.ImportFrom)]
    imported += [a.name for n in tree.body if isinstance(n, ast.Import) for a in n.names]
    assert [m for m in imported if m not in (*ALLOWED, "__future__")] == []


@pytest.mark.parametrize("name", MODULES)
def test_no_local_name_hides_a_definition_of_the_file(name: str) -> None:
    source = read(name)
    hidden = []
    bodies = [s for s in source.defs.values() if isinstance(s, ast.FunctionDef | ast.ClassDef)]
    for stmt in bodies:
        for node in ast.walk(stmt):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store) and node.id in source.defs:
                hidden.append(node.id)
            if isinstance(node, ast.arg) and node.arg in source.defs:
                hidden.append(node.arg)
    assert hidden == []


@pytest.mark.parametrize("name", MODULES)
def test_every_name_a_program_may_import_is_in_the_real_module(name: str) -> None:
    real = importlib.import_module(name)
    missing = [n for n in provided(name) if n not in dir(real)]
    assert missing == []


def test_itertools_gives_what_cpython_gives() -> None:
    lib = load("itertools")
    xs, ys = [3, 1, 4, 1, 5, 9, 2, 6], ["a", "b", "c"]
    assert list(lib.chain(xs, ys)) == list(itertools.chain(xs, ys))
    assert list(lib.chain__from_iterable([xs, [], ys])) == list(itertools.chain.from_iterable([xs, [], ys]))
    assert list(lib.pairwise(xs)) == list(itertools.pairwise(xs))
    assert list(lib.pairwise([1])) == list(itertools.pairwise([1]))
    assert list(lib.product(xs[:3], ys)) == list(itertools.product(xs[:3], ys))
    assert [list(lib.islice(xs, n)) for n in (0, 3, 20)] == [list(itertools.islice(xs, n)) for n in (0, 3, 20)]
    assert list(itertools.islice(lib.count(4, 3), 5)) == list(itertools.islice(itertools.count(4, 3), 5))
    assert list(itertools.islice(lib.repeat("x"), 3)) == list(itertools.islice(itertools.repeat("x"), 3))
    assert list(lib.repeat("x", 2)) == list(itertools.repeat("x", 2)) and list(lib.repeat(1, -1)) == []
    assert list(lib.accumulate_sum(xs)) == list(itertools.accumulate(xs))
    assert list(lib.accumulate(xs, operator.add)) == list(itertools.accumulate(xs, operator.add))
    assert list(lib.accumulate(xs, max)) == list(itertools.accumulate(xs, max))
    assert list(lib.takewhile(lambda n: n < 5, xs)) == list(itertools.takewhile(lambda n: n < 5, xs))
    assert list(lib.dropwhile(lambda n: n < 5, xs)) == list(itertools.dropwhile(lambda n: n < 5, xs))
    zipped = list(itertools.zip_longest(xs[:2], ys, fillvalue=0))
    assert list(lib.zip_longest(xs[:2], ys, fillvalue=0)) == zipped
    grouped = [(k, list(g)) for k, g in itertools.groupby(xs, lambda n: n % 2)]
    assert [(k, list(g)) for k, g in lib.groupby(xs, lambda n: n % 2)] == grouped
    assert list(lib.groupby([], lambda n: n)) == []
    assert [(k, list(g)) for k, g in lib.groupby_values(xs)] == [(k, list(g)) for k, g in itertools.groupby(xs)]
    assert list(lib.zip_longest_none(xs[:2], ys)) == list(itertools.zip_longest(xs[:2], ys))
    assert list(lib.islice_range(xs, 1, 6, 2)) == list(itertools.islice(xs, 1, 6, 2))
    assert list(lib.islice_range(xs, 2, None)) == list(itertools.islice(xs, 2, None))
    assert list(itertools.islice(lib.cycle(ys), 7)) == list(itertools.islice(itertools.cycle(ys), 7))
    assert list(lib.cycle([])) == []


@pytest.mark.parametrize("r", [0, 1, 2, 3, 4, 5])
def test_combinations_and_permutations_follow_cpython_order(r: int) -> None:
    lib = load("itertools")
    pool = ["a", "b", "c", "d"]
    assert list(lib.combinations(pool, r)) == list(itertools.combinations(pool, r))
    assert list(lib.permutations(pool, r)) == list(itertools.permutations(pool, r))
    assert list(lib.permutations(pool)) == list(itertools.permutations(pool))
    assert list(lib.permutations([], r)) == list(itertools.permutations([], r))


def test_itertools_raises_what_cpython_raises() -> None:
    lib = load("itertools")
    for call in (
        lambda m: list(m.combinations([1], -1)),
        lambda m: list(m.permutations([1], -1)),
        lambda m: list(m.islice([1], -1)),
    ):
        with pytest.raises(ValueError) as real:
            call(itertools)
        with pytest.raises(ValueError) as ours:
            call(lib)
        assert str(ours.value) == str(real.value)


@pytest.mark.skipif(sys.version_info < (3, 12), reason="itertools.batched is new in 3.12")
def test_batched_gives_what_cpython_gives() -> None:
    lib = load("itertools")
    assert list(lib.batched(range(7), 3)) == [(0, 1, 2), (3, 4, 5), (6,)]
    with pytest.raises(ValueError, match="n must be at least one"):
        list(lib.batched([1], 0))


def test_functools_reduce_gives_what_cpython_gives() -> None:
    lib = load("functools")
    assert lib.reduce(operator.add, [1, 2, 3]) == functools.reduce(operator.add, [1, 2, 3])
    assert lib.reduce_with_initial(operator.mul, [1, 2, 3], 10) == functools.reduce(operator.mul, [1, 2, 3], 10)
    assert lib.reduce(operator.add, [7]) == 7
    assert lib.reduce_with_initial(operator.add, [], 5) == functools.reduce(operator.add, [], 5)
    assert lib.reduce_with_initial(operator.sub, [1, 2], 10) == functools.reduce(operator.sub, [1, 2], 10)
    with pytest.raises(TypeError) as real:
        functools.reduce(operator.add, [])
    with pytest.raises(TypeError) as ours:
        lib.reduce(operator.add, [])
    assert str(ours.value) == str(real.value)


def test_operator_functions_give_what_cpython_gives() -> None:
    lib = load("operator")
    for name in provided("operator"):
        if name in ("itemgetter", "attrgetter"):
            continue
        real = getattr(operator, name)
        arity = 1 if name in ("abs", "invert", "neg", "not_", "pos") else 2
        for a in (-3, 0, 5):
            args = (a,) if arity == 1 else (a, 2)
            assert getattr(lib, name)(*args) == real(*args), name


def test_heapq_gives_what_cpython_gives() -> None:
    lib = load("heapq")
    data = [5, 3, 8, 1, 9, 2, 7, 3, 3, -4]
    ours: list[int] = []
    real: list[int] = []
    for n in data:
        lib.heappush(ours, n)
        heapq.heappush(real, n)
        assert ours == real
    while real:
        assert lib.heappop(ours) == heapq.heappop(real)
        assert ours == real
    mine, theirs = list(data), list(data)
    lib.heapify(mine)
    heapq.heapify(theirs)
    assert mine == theirs
    assert lib.heappushpop(mine, 0) == heapq.heappushpop(theirs, 0) and mine == theirs
    assert lib.heappushpop(mine, 99) == heapq.heappushpop(theirs, 99) and mine == theirs
    assert lib.heapreplace(mine, 4) == heapq.heapreplace(theirs, 4) and mine == theirs
    for n in (-1, 0, 3, 50):
        assert lib.nsmallest(n, data) == heapq.nsmallest(n, data)
        assert lib.nlargest(n, data) == heapq.nlargest(n, data)
    for call in (lib.heappop, heapq.heappop):
        with pytest.raises(IndexError, match="index out of range"):
            call([])


def test_bisect_gives_what_cpython_gives() -> None:
    lib = load("bisect")
    xs = [1, 3, 3, 3, 5, 8]
    for x in range(-1, 10):
        for lo, hi in ((0, None), (1, 4), (2, 2)):
            assert lib.bisect_left(xs, x, lo, hi) == bisect.bisect_left(xs, x, lo, hi)
            assert lib.bisect_right(xs, x, lo, hi) == bisect.bisect_right(xs, x, lo, hi)
            assert lib.bisect(xs, x, lo, hi) == bisect.bisect(xs, x, lo, hi)
    mine, theirs = list(xs), list(xs)
    for x in (4, 3, 0, 9):
        lib.insort(mine, x)
        bisect.insort(theirs, x)
        lib.insort_left(mine, x)
        bisect.insort_left(theirs, x)
    assert mine == theirs
    with pytest.raises(ValueError, match="lo must be non-negative"):
        lib.bisect_left(xs, 1, -1)


def test_deque_gives_what_cpython_gives() -> None:
    lib = load("collections")
    ours, real = lib.deque__of([1, 2, 3]), collections.deque([1, 2, 3])
    for step in range(60):
        n = step % 7
        for d in (ours, real):
            if n in (0, 1):
                d.append(step)
            elif n == 2:
                d.appendleft(step)
            elif n == 5:
                d.rotate(step)
            elif n == 6:
                d.extend([step, 1])
                d.extendleft([step])
        if n == 3 and real:
            assert ours.pop() == real.pop()
        if n == 4 and real:
            assert ours.popleft() == real.popleft()
        assert list(ours) == list(real) and len(ours) == len(real)
        assert repr(ours) == repr(real)


def test_a_bounded_deque_gives_what_cpython_gives() -> None:
    lib = load("collections")
    for maxlen in (0, 1, 3):
        ours, real = lib.deque__of([1, 2, 3, 4], maxlen), collections.deque([1, 2, 3, 4], maxlen)
        for n in range(6):
            for d in (ours, real):
                d.append(n)
                d.appendleft(-n)
            assert list(ours) == list(real) and ours.maxlen == real.maxlen and repr(ours) == repr(real)
    for deque in (lib.deque(), collections.deque()):
        for call in (deque.pop, deque.popleft):
            with pytest.raises(IndexError, match="pop from an empty deque"):
                call()


def counters(words: list[str]) -> tuple[Any, Any, Any]:
    lib = load("collections")
    return lib, lib.Counter(words), collections.Counter(words)


def test_counter_gives_what_cpython_gives() -> None:
    lib, ours, real = counters(["b", "a", "b", "c", "b", "a", "d", "e", "e"])
    assert ours.most_common() == real.most_common()
    assert [ours.most_common(n) for n in (0, 1, 2, 9)] == [real.most_common(n) for n in (0, 1, 2, 9)]
    assert ours.total() == real.total() and repr(ours) == repr(real)
    for c in (ours, real):
        c.update(["c", "c", "z"])
        c.subtract(["b", "q"])
    assert ours.most_common() == real.most_common() and list(ours.elements()) == list(real.elements())
    assert ours["missing"] == real["missing"] and len(ours) == len(real) and list(ours) == list(real)
    assert repr(lib.Counter()) == repr(collections.Counter())


def test_statistics_gives_what_cpython_gives() -> None:
    lib = load("statistics")
    data = [2.5, 3.5, 1.0, 4.0, 4.0, 9.25, 0.125]
    for name in ("mean", "fmean", "median", "median_low", "median_high", "pvariance", "variance", "pstdev", "stdev"):
        assert getattr(lib, name)(data) == pytest.approx(getattr(statistics, name)(data), rel=1e-12), name
        assert getattr(lib, name)(data[:4]) == pytest.approx(getattr(statistics, name)(data[:4]), rel=1e-12), name
    assert lib.mode([1, 2, 2, 3, 3]) == statistics.mode([1, 2, 2, 3, 3])
    assert lib.mode(["x", "y", "y"]) == statistics.mode(["x", "y", "y"])
    assert lib.mean([0.1] * 10) == statistics.mean([0.1] * 10)
    assert issubclass(lib.StatisticsError, ValueError)


@pytest.mark.parametrize(
    "name", ["mean", "fmean", "median", "median_low", "median_high", "mode", "pvariance", "variance", "stdev", "pstdev"]
)
def test_statistics_raises_what_cpython_raises(name: str) -> None:
    lib = load("statistics")
    for data in ([], [1.0]):
        try:
            getattr(statistics, name)(data)
        except statistics.StatisticsError as e:
            with pytest.raises(lib.StatisticsError) as ours:
                getattr(lib, name)(data)
            assert str(ours.value) == str(e)
        else:
            assert getattr(lib, name)(data) == getattr(statistics, name)(data)


def test_string_constants_are_cpythons() -> None:
    lib = load("string")
    assert {n: getattr(lib, n) for n in provided("string")} == {n: getattr(string, n) for n in provided("string")}


@pytest.mark.parametrize(
    "text",
    [
        "",
        "a",
        "   a\n    b\n\n  \n   c",
        "\ta\n\t b",
        "\t\ta\n\t b",
        "x\n  y",
        "  x\n  y\n",
        "    \n    x\n   ",
        "  a\r\n  b",
        "\n\n  a\n\n   b\n",
        " \t a\n \tb\n \t  c",
    ],
)
def test_dedent_gives_what_cpython_gives(text: str) -> None:
    assert load("textwrap").dedent(text) == textwrap.dedent(text)


def test_the_import_is_replaced_by_the_definitions_it_needs() -> None:
    tree, errors = included("from textwrap import dedent\n\n\ndef main() -> None:\n    print(dedent('x'))\n")
    names = functions(tree)
    assert names == ["_textwrap_common_prefix", "_textwrap_common_margin", "_textwrap_dedent", "main"]
    assert errors.shown["_textwrap_dedent"] == "dedent"
    assert not [n for n in tree.body if isinstance(n, ast.ImportFrom) and n.module == "textwrap"]


def test_library_code_lies_before_line_one_so_no_error_can_point_at_a_program_line() -> None:
    tree, _ = included("from itertools import chain\n\nprint(list(chain([1], [2])))\n")
    library = [n for n in tree.body if n.lineno < 0]
    assert library
    assert all(getattr(part, "lineno", -1) < 0 for n in library for part in ast.walk(n))


def test_only_what_the_program_names_is_added() -> None:
    tree, _ = included("from itertools import chain, count\n\nprint(count)\n")
    assert functions(tree) == ["_itertools_count"]


def test_an_internal_name_never_meets_the_programs_own() -> None:
    tree, errors = included("from itertools import chain\n\n\ndef _itertools_chain() -> None:\n    chain([1], [2])\n")
    assert functions(tree) == ["_itertools_chain_", "_itertools_chain"]
    assert errors.shown == {"_itertools_chain_": "chain", "_itertools_T": "T"}


def test_two_imports_of_one_module_add_its_definitions_once() -> None:
    tree, _ = included("from heapq import heappop\nfrom heapq import heappush\n\nprint(heappop, heappush)\n")
    names = functions(tree)
    assert names == ["_heapq_siftdown", "_heapq_siftup", "_heapq_heappush", "_heapq_heappop"]


def test_a_module_name_gives_its_members_and_chain_gives_from_iterable() -> None:
    tree, _ = included("import itertools\nfrom itertools import chain\n\nprint(itertools.chain, chain.from_iterable)\n")
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and n.lineno > 0}
    assert {"_itertools_chain", "_itertools_chain__from_iterable"} <= used
    assert "itertools" not in used


def test_a_getter_becomes_a_lambda() -> None:
    tree, _ = included(
        "from operator import attrgetter, itemgetter\n\nprint(sorted(xs, key=itemgetter(1, 0)), attrgetter('a.b'))"
    )
    lambdas = sorted(ast.unparse(n) for n in ast.walk(tree) if isinstance(n, ast.Lambda))
    assert lambdas == [
        "lambda _operator_item: (_operator_item[1], _operator_item[0])",
        "lambda _operator_item: _operator_item.a.b",
    ]


def test_a_defaultdict_is_a_copy_of_the_template_for_its_kind_of_value() -> None:
    source = "from collections import defaultdict\n\nd: defaultdict[str, list[int]] = defaultdict(list)\n"
    tree, errors = included(source)
    assert classes_of(tree) == ["_collections_defaultdict_of_list"]
    assert errors.shown["_collections_defaultdict_of_list"] == "defaultdict"
    last = ast.unparse(tree.body[-1])
    assert last == "d: _collections_defaultdict_of_list[str, int] = _collections_defaultdict_of_list()"
    template = ast.unparse(next(n for n in tree.body if isinstance(n, ast.ClassDef)))
    assert "made" not in template and "FACTORY" not in template and "<class 'list'>" in template


def test_two_kinds_of_value_give_two_copies() -> None:
    source = (
        "from collections import defaultdict\n\na: defaultdict[str, int] = defaultdict(int)\nb = defaultdict(str)\n"
    )
    tree, _ = included(source)
    classes = classes_of(tree)
    assert classes == ["_collections_defaultdict_of_int", "_collections_defaultdict_of_str"]


def test_a_cached_function_is_a_wrapper_over_a_table_and_the_function() -> None:
    tree, errors = included("from functools import cache\n\n\n@cache\ndef f(n: int) -> int:\n    return n\n")
    assert functions(tree) == ["f", "_functools_body_f"]
    assert ast.unparse(tree.body[0]).startswith("_functools_memo_f: dict[int, int] = {}")
    assert errors.shown["_functools_body_f"] == "f"


def test_a_partial_of_literals_is_a_lambda() -> None:
    function = "def f(a: int, b: int, c: int) -> int:\n    return a\n"
    source = f"from functools import partial\n\n\n{function}\n\ng = partial(f, 1, -2)\n"
    tree, _ = included(source)
    assert ast.unparse(tree.body[-1]) == "g = lambda _functools_partial0: f(1, -2, _functools_partial0)"


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("from itertools import tee\n", "typethon's `itertools` has no `tee`; it provides `accumulate`"),
        ("from functools import cache\nf = cache\n", "`cache` works only as the decorator"),
        (
            "from functools import lru_cache\n\n@lru_cache(maxsize=0)\ndef f(n: int) -> int:\n    return n\n",
            "a table of a known size",
        ),
        ("from functools import cache\n\n@cache\ndef f(x: float) -> float:\n    return x\n", "a cached function takes"),
        (
            "from functools import partial\n\ndef f(a: int) -> int:\n    return a\n\ng = partial(f, n)\n",
            "takes a function of this module",
        ),
        ("from collections import namedtuple\n", "`collections.namedtuple` is a function that makes a class"),
        ("from collections import defaultdict\nd = defaultdict(lambda: 1)\n", "`defaultdict` takes one factory"),
        ("from collections import defaultdict\nd: defaultdict[str, float | None] = {}\n", "takes a value type"),
        ("from collections import defaultdict\nx = defaultdict\n", "`defaultdict` works only as"),
        ("from functools import cached_property\n", "typethon has no `functools.cached_property`"),
        ("from itertools import chain as link\n", "imported under its own name"),
        ("from itertools import *\n", "has no `*`"),
        ("import itertools as it\n", "imported under its own name"),
        ("import itertools, math\n", "a statement of its own"),
        ("import itertools\nx = itertools\n", "`itertools` is a module"),
        ("import itertools\nx = itertools.tee\n", "typethon's `itertools` has no `tee`"),
        ("from itertools import count\ncount = 1\n", "cannot be defined again"),
        ("from operator import itemgetter\nf = itemgetter\n", "which becomes a lambda"),
        ("from operator import itemgetter\nf = itemgetter(k)\n", "takes literal item numbers or keys"),
        ("from operator import attrgetter\nf = attrgetter('a b')\n", "takes literal attribute names"),
    ],
)
def test_what_the_library_does_not_give_is_refused_at_the_import_or_the_use(source: str, message: str) -> None:
    assert message in refused(source)


PROGRAMS_WITH_ERRORS = [
    "from itertools import chain\n\n\ndef main() -> None:\n    print(list(chain([1], ['a'])))\n",
    "from heapq import heappush\n\n\ndef main() -> None:\n    xs = [1.5]\n    heappush(xs, 2)\n",
    "from bisect import bisect_left\n\n\ndef main() -> None:\n    print(bisect_left(['a'], 'b'))\n",
]


@pytest.mark.parametrize("source", PROGRAMS_WITH_ERRORS)
def test_an_error_in_a_library_call_is_reported_in_the_program_and_with_the_names_it_wrote(source: str) -> None:
    with pytest.raises(CompileError) as info:
        driver.check(source)
    shown = str(info.value)
    assert info.value.diagnostics
    assert all(1 <= d.span.line <= source.count("\n") + 1 for d in info.value.diagnostics)
    assert all(1 <= n.span.line for d in info.value.diagnostics for n in d.notes)
    assert all(d.fix is None or all(e.span.line >= 1 for e in d.fix.edits) for d in info.value.diagnostics)
    assert not [m for m in MODULES if f"_{m}_" in shown]


def test_the_special_methods_of_a_deque_give_what_cpython_gives() -> None:
    lib = load("collections")
    ours, real = lib.deque__of([1, 2, 3, 4]), collections.deque([1, 2, 3, 4])
    assert [ours[i] for i in (0, -1, 2)] == [real[i] for i in (0, -1, 2)]
    for d in (ours, real):
        d[1] = 9
        del d[0]
        d.insert(1, 5)
        d.remove(4)
        d.reverse()
    assert list(ours) == list(real) and (9 in ours) == (9 in real) and (7 in ours) == (7 in real)
    assert ours.count(5) == real.count(5) and ours.index(9) == real.index(9)
    assert (ours == lib.deque__of(real)) and (lib.deque__of([1]) == lib.deque__of([2])) == (
        real == collections.deque([2])
    )
    for index in (3, -4, 99):
        for d in (ours, real):
            with pytest.raises(IndexError, match="deque index out of range"):
                d.__getitem__(index)
    calls = ((lambda d: d.index(77), True), (lambda d: d.remove(77), False), (lambda d: d.insert(0, 1), True))
    for call, same_text in calls:
        outcome = []
        for d in (collections.deque([1], 1), lib.deque__of([1], 1)):
            with pytest.raises((ValueError, IndexError)) as info:
                call(d)
            outcome.append((type(info.value), str(info.value)))
        assert outcome[0][0] is outcome[1][0]
        assert not same_text or outcome[0][1] == outcome[1][1]


def test_the_special_methods_of_a_counter_give_what_cpython_gives() -> None:
    words = ["b", "a", "b", "c", "b", "a"]
    lib, ours, real = counters(words)
    other_ours, other_real = lib.Counter(["a", "x", "x"]), collections.Counter(["a", "x", "x"])
    assert repr(ours + other_ours) == repr(real + other_real)
    assert repr(ours - other_ours) == repr(real - other_real)
    assert (ours == other_ours) == (real == other_real) and (ours == lib.Counter(words)) is True
    for c in (ours, real):
        c["q"] += 2
        c["a"] = 10
        del c["b"]
        del c["missing"]
    assert repr(ours) == repr(real) and list(ours.items()) == list(real.items())
    assert list(ours.keys()) == list(real.keys()) and list(ours.values()) == list(real.values())
    assert ours.get("zz") == real.get("zz") and ours.get("zz", 3) == real.get("zz", 3)
    assert ours.pop("q") == real.pop("q") and repr(ours) == repr(real)
    ours.clear()
    real.clear()
    assert repr(ours) == repr(real) == "Counter()"


def test_an_ordered_dict_gives_what_cpython_gives() -> None:
    lib = load("collections")
    vars(lib)["ORDERED_DICT_REPR"] = int(sys.version_info >= (3, 12))
    ours, real = lib.OrderedDict(), collections.OrderedDict()
    for key, value in (("x", 1), ("y", 2), ("z", 3)):
        ours[key] = value
        real[key] = value
    for d in (ours, real):
        d.move_to_end("x")
        d.move_to_end("z", last=False)
    assert list(ours) == list(real) and list(ours.items()) == list(real.items())
    assert ours.popitem() == real.popitem() and ours.popitem(last=False) == real.popitem(last=False)
    assert ours.setdefault("n", 4) == real.setdefault("n", 4) and ours.get("none") == real.get("none")
    ours["m"] = 0
    real["m"] = 0
    assert repr(ours) == repr(real) and len(ours) == len(real) and ("m" in ours) == ("m" in real)
    assert (ours == lib.OrderedDict__of(list(real.items()))) and not (ours == lib.OrderedDict())
    assert repr(lib.OrderedDict()) == repr(collections.OrderedDict())
    refuses((lambda d: d["gone"], lambda d: d.pop("gone"), lambda d: d.move_to_end("gone")), (ours, real))


def clone(head: str) -> type:
    namespace = dict(vars(load("collections")))
    template = read("collections").defs["defaultdict"]
    assert isinstance(template, ast.ClassDef)
    node = specialized(template, head, "Clone")
    module = ast.fix_missing_locations(ast.Module([node], []))
    exec(compile(module, "<clone>", "exec", flags=__future__.annotations.compiler_flag), namespace)
    return namespace["Clone"]


@pytest.mark.parametrize(
    ("head", "factory"),
    [
        ("int", int),
        ("float", float),
        ("str", str),
        ("bool", bool),
        ("list", list),
        ("set", set),
        ("dict", dict),
        ("deque", collections.deque),
        ("Counter", collections.Counter),
        ("OrderedDict", collections.OrderedDict),
    ],
)
def test_a_default_dict_copy_gives_what_cpython_gives(head: str, factory: type) -> None:
    ours, real = clone(head)(), collections.defaultdict(factory)
    assert repr(ours) == repr(real) and len(ours) == len(real)
    for key in ("a", "b", "a"):
        assert repr(ours[key]) == repr(real[key])
    assert repr(ours) == repr(real) and len(ours) == len(real) and ("a" in ours) == ("a" in real)
    assert ("zz" in ours) == ("zz" in real) and list(ours) == list(real)
    assert list(ours.keys()) == list(real.keys()) and repr(list(ours.values())) == repr(list(real.values()))
    assert repr(list(ours.items())) == repr(list(real.items())) and ours.get("zz") == real.get("zz")
    assert repr(ours.pop("a")) == repr(real.pop("a"))
    assert repr(ours.setdefault("q", factory())) == repr(real.setdefault("q", factory()))
    del ours["b"]
    del real["b"]
    assert repr(ours) == repr(real)
    refuses((lambda d: d.pop("gone"), lambda d: d.__delitem__("gone")), (ours, real))
    ours.clear()
    real.clear()
    assert repr(ours) == repr(real)
