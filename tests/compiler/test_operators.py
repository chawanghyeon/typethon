import contextlib
import io
import itertools
import math
from pathlib import Path

import pytest
from support.native import GUARD, run_cpython, run_native

from typethon import driver
from typethon.diagnostics.errors import CompileError
from typethon.middle.types import leaves_64_bits
from typethon.mir.build_loops import NONNEGATIVE, TOO_BIG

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
VALUE_TYPE_ERRORS = ("ord() expected a character",)


def snippets() -> list[str]:
    out = [f"a = {x}\n    b = {y}\n    r = a {op} b\n    print(r)" for x, y in PAIRS for op in [*BINARY, *COMPARE]]
    out += [f"a = {x}\n    b = {y}\n    a {op}= b\n    r = a\n    print(r)" for x, y in PAIRS for op in BINARY]
    out += [f"a = {x}\n    r = {f}(a)\n    print(r)" for x in SAMPLES for f in UNARY_CALLS]
    out += [f"a = {x}\n    b = {y}\n    r = {f}(a, b)\n    print(r)" for x, y in PAIRS for f in BINARY_CALLS]
    return out


def program(body: str) -> str:
    return f"import math\n\n\ndef main() -> None:\n    {body}\n"


def failing_line(body: str) -> int:
    lines = body.split("\n    ")
    first = program("").count("\n")
    return first + next(i for i, line in enumerate(lines) if not line.startswith(("a = ", "b = ")))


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


def cpython_outcome(body: str) -> str:
    return cpython_run(body)[0]


def typethon_accepts(body: str) -> bool:
    try:
        driver.check(program(body) + GUARD)
    except CompileError:
        return False
    return True


def combined(bodies: list[str]) -> str:
    funcs = "".join(f"def case_{i}() -> None:\n    print({i})\n    {b}\n\n\n" for i, b in enumerate(bodies))
    calls = "".join(f"    case_{i}()\n" for i in range(len(bodies)))
    return f"import math\n\n\n{funcs}def main() -> None:\n{calls}{GUARD}"


def test_typethon_rejects_what_cpython_rejects() -> None:
    wrong = [b for b in snippets() if cpython_outcome(b) == "rejected" and typethon_accepts(b)]
    assert wrong == []


ACCEPTED = [b for b in snippets() if typethon_accepts(b) and cpython_outcome(b) == "printed"]
BATCH = 300
BATCHES = [ACCEPTED[i : i + BATCH] for i in range(0, len(ACCEPTED), BATCH)]


@pytest.mark.parametrize("batch", BATCHES, ids=[f"batch{i}" for i in range(len(BATCHES))])
def test_every_accepted_operator_compiles_and_prints_what_cpython_prints(batch: list[str], tmp_path: Path) -> None:
    code = combined(batch)
    got = run_native(code, tmp_path, "ops")
    want = run_cpython(code)
    assert (got.returncode, want.returncode) == (0, 0), got.stderr + want.stderr
    assert got.stdout.splitlines() == want.stdout.splitlines()


STOPPING = [b for b in snippets() if cpython_outcome(b) in ("raised", "overflowed") and typethon_accepts(b)]


@pytest.mark.parametrize("body", STOPPING)
def test_an_accepted_operator_stops_where_cpython_raises_or_leaves_64_bits(body: str, tmp_path: Path) -> None:
    got = run_native(program(body) + GUARD, tmp_path)
    assert (got.returncode, got.stderr) == (101, f"panic at line {failing_line(body)}: {cpython_run(body)[1]}\n")
