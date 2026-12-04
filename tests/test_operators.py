import contextlib
import io
import itertools
import subprocess
import sys
from pathlib import Path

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
    exe = tmp_path / "ops"
    driver.build(code, exe, sanitize=True, count_allocs=True)
    got = subprocess.run([str(exe)], check=False, capture_output=True, text=True)
    want = subprocess.run([sys.executable, "-c", code], check=True, capture_output=True, text=True)
    assert got.returncode == 0, got.stderr
    assert got.stdout.splitlines() == want.stdout.splitlines()
