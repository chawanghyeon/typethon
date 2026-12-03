import subprocess
import sys
from pathlib import Path

import pytest

from typethon import driver

ROOT = Path(__file__).parent.parent
PROGRAMS = sorted((ROOT / "tests" / "programs").glob("*.py")) + [ROOT / "examples" / "hello.py"]


def run_native(code: str, tmp_path: Path, name: str = "prog") -> subprocess.CompletedProcess[str]:
    exe = tmp_path / name
    driver.build(code, exe, sanitize=True, count_allocs=True)
    return subprocess.run([str(exe)], capture_output=True, text=True)


@pytest.mark.parametrize("path", PROGRAMS, ids=lambda p: p.stem)
def test_output_matches_cpython(path: Path, tmp_path: Path) -> None:
    expected = subprocess.run([sys.executable, str(path)], capture_output=True, text=True, check=True).stdout
    got = run_native(path.read_text(), tmp_path, path.stem)
    assert got.returncode == 0, got.stderr
    assert got.stdout == expected


PANICS = [
    ("xs = [1]\n    print(xs[1])", "panic at line 4: list index out of range"),
    ("xs = [1]\n    print(xs[-2])", "panic at line 4: list index out of range"),
    ("n = 0\n    print(1 // n)", "panic at line 4: integer division or modulo by zero"),
    ("xs: list[int] = []\n    xs.pop()", "panic at line 4: pop from empty list"),
    ("for i in range(0, 5, 0):\n        pass", "panic at line 3: range() step must not be zero"),
]


@pytest.mark.parametrize(("body", "message"), PANICS)
def test_panics(body: str, message: str, tmp_path: Path) -> None:
    got = run_native(f"\ndef main() -> None:\n    {body}\n", tmp_path)
    assert got.returncode == 101
    assert message in got.stderr


def test_copy_is_deep_and_independent(tmp_path: Path) -> None:
    code = """
from dataclasses import dataclass

@dataclass
class Box:
    tag: str
    rows: list[list[int]]

def main() -> None:
    a = Box("a", [[1], [2]])
    b = a.copy()
    b.rows[0].append(9)
    b.tag += "!"
    s = b.tag.copy()
    print(a.rows, a.tag, b.rows, b.tag, s)
"""
    got = run_native(code, tmp_path)
    assert got.returncode == 0, got.stderr
    assert got.stdout == "[[1], [2]] a [[1, 9], [2]] a! a!\n"


def test_inout_changes_the_callers_value(tmp_path: Path) -> None:
    code = """
from typethon import inout

def add_all(out: inout[str], parts: list[str]) -> None:
    for p in parts:
        out += p

def bump(n: inout[int]) -> None:
    n += 1

def main() -> None:
    s = "a"
    add_all(s, ["b", "c"])
    n = 1
    bump(n)
    print(s, n)
"""
    got = run_native(code, tmp_path)
    assert got.returncode == 0, got.stderr
    assert got.stdout == "abc 2\n"


def test_float_operations_follow_ieee_754(tmp_path: Path) -> None:
    code = """
import math

def main() -> None:
    zero = 0.0
    print(1.0 / zero, -1.0 / zero, zero / zero, 1 / 0, 5.0 // zero, 5.0 % zero)
    print(math.sqrt(-1.0), math.log(zero), math.log(-1.0))
"""
    got = run_native(code, tmp_path)
    assert got.returncode == 0, got.stderr
    assert got.stdout == "inf -inf nan inf inf nan\nnan -inf nan\n"
