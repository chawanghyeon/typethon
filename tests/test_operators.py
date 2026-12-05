import contextlib
import io
import itertools
from pathlib import Path

import pytest
from native import GUARD, run_cpython, run_native

from typethon import driver
from typethon.errors import CompileError
from typethon.types import leaves_64_bits

VALUES = {
    "int": ["7", "-3", "9223372036854775807", "0", "1", "-1", "64"],
    "float": ["2.5", "-0.5", "1e300", 'float("inf")', 'float("nan")'],
    "bool": ["True", "False"],
    "str": ['"ab"', '"é"'],
    "list[int]": ["[1, 2]", "[-4]"],
    "list[str]": ['["a", "b"]'],
    "tuple": ["(1, 2)", "(2,)"],
    "list[float]": ["[1.5, 2.0]"],
    "tuple[int, str]": ['(1, "a")'],
}
BINARY = ["+", "-", "*", "/", "//", "%", "<<", ">>", "&", "|", "^"]
COMPARE = ["==", "!=", "<", "<=", ">", ">=", "in", "not in"]
PAIRS = list(itertools.product([v for values in VALUES.values() for v in values], repeat=2))


def snippets() -> list[str]:
    out = [f"a = {x}\n    b = {y}\n    r = a {op} b\n    print(r)" for x, y in PAIRS for op in [*BINARY, *COMPARE]]
    out += [f"a = {x}\n    b = {y}\n    a {op}= b\n    r = a\n    print(r)" for x, y in PAIRS for op in BINARY]
    return out


def program(body: str) -> str:
    return f"def main() -> None:\n    {body}\n"


def cpython_run(body: str) -> tuple[str, str]:
    scope: dict[str, object] = {}
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            exec(body.replace("\n    ", "\n"), scope)
    except TypeError:
        return "rejected", ""
    except MemoryError:
        return "raised", "integer result does not fit in 64 bits" if "<<" in body else "out of memory"
    except (ArithmeticError, ValueError) as err:
        return ("deviates" if str(err).startswith("float") else "raised"), str(err)
    if leaves_64_bits(scope["r"]):
        return "overflowed", "integer result does not fit in 64 bits"
    return "printed", ""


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
    return f"{funcs}def main() -> None:\n{calls}{GUARD}"


def test_typethon_rejects_what_cpython_rejects() -> None:
    wrong = [b for b in snippets() if cpython_outcome(b) == "rejected" and typethon_accepts(b)]
    assert wrong == []


def test_every_accepted_operator_compiles_and_prints_what_cpython_prints(tmp_path: Path) -> None:
    accepted = [b for b in snippets() if typethon_accepts(b) and cpython_outcome(b) == "printed"]
    code = combined(accepted)
    got = run_native(code, tmp_path, "ops")
    want = run_cpython(code)
    assert (got.returncode, want.returncode) == (0, 0), got.stderr + want.stderr
    assert got.stdout.splitlines() == want.stdout.splitlines()


STOPPING = [b for b in snippets() if cpython_outcome(b) in ("raised", "overflowed") and typethon_accepts(b)]


@pytest.mark.parametrize("body", STOPPING)
def test_an_accepted_operator_stops_where_cpython_raises_or_leaves_64_bits(body: str, tmp_path: Path) -> None:
    got = run_native(program(body) + GUARD, tmp_path)
    assert (got.returncode, got.stderr) == (101, f"panic at line 4: {cpython_run(body)[1]}\n")
