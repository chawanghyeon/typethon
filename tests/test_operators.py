import contextlib
import io
import itertools
from pathlib import Path

from native import run_cpython, run_native

from typethon import driver
from typethon.errors import CompileError

VALUES = {
    "int": "7",
    "float": "2.5",
    "bool": "True",
    "str": '"ab"',
    "list[int]": "[1, 2]",
    "list[str]": '["a", "b"]',
    "tuple": "(1, 2)",
    "list[float]": "[1.5, 2.0]",
    "tuple[int, str]": '(1, "a")',
}
BINARY = ["+", "-", "*", "/", "//", "%", "<<", ">>", "&", "|", "^"]
COMPARE = ["==", "!=", "<", "<=", ">", ">=", "in", "not in"]
PAIRS = list(itertools.product(VALUES.values(), repeat=2))


def snippets() -> list[str]:
    out = [f"a = {x}\n    b = {y}\n    print(a {op} b)" for x, y in PAIRS for op in [*BINARY, *COMPARE]]
    out += [f"a = {x}\n    b = {y}\n    a {op}= b\n    print(a)" for x, y in PAIRS for op in BINARY]
    return out


def program(body: str) -> str:
    return f"def main() -> None:\n    {body}\n"


def cpython_accepts(body: str) -> bool:
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            exec(program(body) + "main()\n", {})
    except TypeError:
        return False
    return True


def typethon_accepts(body: str) -> bool:
    try:
        driver.check(program(body))
    except CompileError:
        return False
    return True


def combined(bodies: list[str]) -> str:
    funcs = "".join(f"def case_{i}() -> None:\n    print({i})\n    {b}\n\n\n" for i, b in enumerate(bodies))
    calls = "".join(f"    case_{i}()\n" for i in range(len(bodies)))
    return f'{funcs}def main() -> None:\n{calls}\n\nif __name__ == "__main__":\n    main()\n'


def test_typethon_rejects_what_cpython_rejects() -> None:
    wrong = [b for b in snippets() if not cpython_accepts(b) and typethon_accepts(b)]
    assert wrong == []


def test_every_accepted_operator_compiles_and_prints_what_cpython_prints(tmp_path: Path) -> None:
    accepted = [b for b in snippets() if typethon_accepts(b)]
    code = combined(accepted)
    got = run_native(code, tmp_path, "ops")
    want = run_cpython(code)
    assert (got.returncode, want.returncode) == (0, 0), got.stderr + want.stderr
    assert got.stdout.splitlines() == want.stdout.splitlines()
