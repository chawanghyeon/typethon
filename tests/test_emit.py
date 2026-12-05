import re
import subprocess
from pathlib import Path

import pytest
from native import GUARD, PROGRAMS

from typethon import driver

INITIALIZED = re.compile(r"^    \S.* _\d+ = (NULL|\{0\});$", re.MULTILINE)


def test_temporaries_are_declared_without_initializers() -> None:
    lines = "".join(f'    print({i}, f"[{{{i}:>5}}]")\n' for i in range(20))
    code = driver.to_c("def main() -> None:\n" + lines + GUARD)
    assert INITIALIZED.findall(code) == []


WARNINGS = ["-Werror=uninitialized", "-Werror=sometimes-uninitialized", "-Werror=conditional-uninitialized"]


@pytest.mark.parametrize("path", PROGRAMS, ids=lambda p: p.stem)
def test_no_local_is_read_before_it_is_assigned(path: Path, tmp_path: Path) -> None:
    c_path = tmp_path / "prog.c"
    c_path.write_text(driver.to_c(path.read_text()))
    result = subprocess.run(
        ["clang", "-std=c11", "-fsyntax-only", *WARNINGS, str(c_path)], check=False, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr


STDIO_OUTPUT = re.compile(r"\b(putchar|fputs|fwrite|printf)\(|\bstdout\b")


@pytest.mark.parametrize("path", PROGRAMS, ids=lambda p: p.stem)
def test_output_goes_through_the_runtime_buffer(path: Path) -> None:
    assert STDIO_OUTPUT.findall(driver.to_c(path.read_text())) == []
