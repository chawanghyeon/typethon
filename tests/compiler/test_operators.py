import bisect
import contextlib
import io
import itertools
import math
from pathlib import Path

import pytest
from support import cache
from support.native import GUARD, blamed, case_line, run_cases, run_cpython

from typethon import driver
from typethon.diagnostics.errors import CompileError
from typethon.middle.types import leaves_64_bits
from typethon.mir.build_checks import NONNEGATIVE, TOO_BIG

VALUES = {
    "int": ["7", "-3", "9223372036854775807", "0", "1", "-1", "64"],
    "float": ["2.5", "-0.5", "1e300", 'float("inf")', 'float("nan")'],
    "bool": ["True", "False"],
    "str": ['"ab"', '"é"'],
    "bytes": ['b"ab"', 'b"\\xff"'],
    "list[int]": ["[1, 2]", "[-4]"],
    "list[str]": ['["a", "b"]'],
    "tuple": ["(1, 2)", "(2,)"],
    "list[float]": ["[1.5, 2.0]"],
    "tuple[int, str]": ['(1, "a")'],
}
BINARY = ["+", "-", "*", "/", "//", "%", "**", "<<", ">>", "&", "|", "^"]
COMPARE = ["==", "!=", "<", "<=", ">", ">=", "in", "not in"]
SAMPLES = [v for values in VALUES.values() for v in values]
PAIRS = list(itertools.product(SAMPLES, repeat=2))
UNARY_CALLS = [
    "str",
    "int",
    "float",
    "abs",
    "chr",
    "ord",
    "round",
    "math.floor",
    "math.ceil",
    "hex",
    "bin",
    "oct",
    "bool",
]
BINARY_CALLS = ["min", "max", "divmod", "round"]
VALUE_TYPE_ERRORS = ("ord() expected a character,", "not all arguments converted", "not enough arguments for format")


def snippets() -> list[str]:
    out = [f"a = {x}\n    b = {y}\n    r = a {op} b\n    print(r)" for x, y in PAIRS for op in [*BINARY, *COMPARE]]
    out += [f"a = {x}\n    b = {y}\n    a {op}= b\n    r = a\n    print(r)" for x, y in PAIRS for op in BINARY]
    out += [f"a = {x}\n    r = {f}(a)\n    print(r)" for x in SAMPLES for f in UNARY_CALLS]
    out += [f"a = {x}\n    b = {y}\n    r = {f}(a, b)\n    print(r)" for x, y in PAIRS for f in BINARY_CALLS]
    return out


def int_power(body: str) -> tuple[str, str] | None:
    if "**" not in body:
        return None
    scope: dict[str, object] = {}
    exec("\n".join(line for line in body.split("\n    ") if line.startswith(("a = ", "b = "))), scope)
    a, b = scope["a"], scope["b"]
    if type(a) is not int or type(b) is not int:
        return None
    if b < 0:
        return "raised", NONNEGATIVE["Pow"]
    return ("overflowed", TOO_BIG) if abs(a) > 1 and b > 64 else None


def cpython_run(body: str) -> tuple[str, str]:
    return int_power(body) or executed(body)


def executed(body: str) -> tuple[str, str]:
    scope: dict[str, object] = {"math": math}
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            exec(body.replace("\n    ", "\n"), scope)
    except TypeError as err:
        return ("raised", str(err)) if str(err).startswith(VALUE_TYPE_ERRORS) else ("rejected", "")
    except MemoryError:
        return "raised", "integer result does not fit in 64 bits" if "<<" in body else "out of memory"
    except (ArithmeticError, ValueError) as err:
        if str(err) == "too many digits in integer":
            return "raised", "integer result does not fit in 64 bits"
        floats = isinstance(err, ZeroDivisionError | OverflowError) and float in map(type, scope.values())
        return ("deviates" if floats else "raised"), str(err)
    if leaves_64_bits(scope["r"]):
        return "overflowed", "integer result does not fit in 64 bits"
    return ("deviates" if isinstance(scope["r"], complex) else "printed"), ""


CHUNK = 500
SNIPPETS = snippets()
CHUNKS = [SNIPPETS[i : i + CHUNK] for i in range(0, len(SNIPPETS), CHUNK)]
HEAD = "import math\nimport sys\n\n\n"


def case(i: int, body: str) -> str:
    return f"def case_{i}() -> None:\n    print({i})\n    {body}\n\n\n"


def combined(cases: dict[int, str], printed: list[int]) -> str:
    calls = "".join(f"        case_{i}()\n" for i in printed)
    picks = "".join(f"    if pick == {i}:\n        case_{i}()\n" for i in cases if i not in printed)
    main = "def main() -> None:\n    pick = int(sys.argv[1]) if len(sys.argv) > 1 else -1\n"
    main += "    if pick == -1:\n        pass\n"
    return HEAD + "".join(case(i, body) for i, body in cases.items()) + main + calls + picks + GUARD


def accepted(bodies: list[str]) -> set[int]:
    return cache.computed("operators", (cache.checker(), HEAD, GUARD, bodies), lambda: taken_from(bodies))


def taken_from(bodies: list[str]) -> set[int]:
    cases = [case(i, body) for i, body in enumerate(bodies)]
    starts = [HEAD.count("\n") + 1 + sum(c.count("\n") for c in cases[:i]) for i in range(len(cases))]
    try:
        driver.check(combined(dict(enumerate(bodies)), []))
    except CompileError as e:
        rejected = {bisect.bisect_right(starts, d.span.line) - 1 for d in e.diagnostics}
        return set(range(len(bodies))) - rejected
    return set(range(len(bodies)))


def failing_line(code: str, i: int, body: str) -> int:
    lines = body.split("\n    ")
    return case_line(code, i) + 2 + next(k for k, line in enumerate(lines) if not line.startswith(("a = ", "b = ")))


@pytest.mark.parametrize("bodies", CHUNKS, ids=[f"chunk{i}" for i in range(len(CHUNKS))])
def test_every_operator_does_what_cpython_does_or_is_rejected(bodies: list[str], tmp_path: Path) -> None:
    taken, outcomes = accepted(bodies), [cpython_run(body) for body in bodies]
    assert [bodies[i] for i in taken if outcomes[i][0] == "rejected"] == []
    printed = [i for i in taken if outcomes[i][0] == "printed"]
    stopping = [i for i in taken if outcomes[i][0] in ("raised", "overflowed")]
    if not printed and not stopping:
        return
    code = combined({i: bodies[i] for i in sorted([*printed, *stopping])}, printed)
    want = run_cpython(code)
    got, *stops = run_cases(code, tmp_path, [[], *([str(i)] for i in stopping)])
    assert (got.returncode, want.returncode) == (0, 0), got.stderr + want.stderr
    assert got.stdout.splitlines() == want.stdout.splitlines()
    wanted = [f"panic at line {failing_line(code, i, bodies[i])}: {outcomes[i][1]}\n" for i in stopping]
    assert [(s.returncode, s.stdout, blamed(s.stderr)) for s in stops] == [
        (101, f"{i}\n", panic) for i, panic in zip(stopping, wanted, strict=True)
    ]
