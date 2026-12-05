import sysconfig
from pathlib import Path

import pytest
from native import GUARD, run_importing

from typethon.cli import main


def test_check_reports_syntax_error_with_line(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "bad.py"
    source.write_text("def main() -> None:\n    x = (\n")
    assert main(["check", str(source)]) == 1
    assert f"{source}:2:" in capsys.readouterr().err


def test_check_accepts_valid_source(tmp_path: Path) -> None:
    source = tmp_path / "ok.py"
    source.write_text("def main() -> None:\n    pass\n" + GUARD)
    assert main(["check", str(source)]) == 0


def test_mir_prints_each_body_before_the_borrow_check(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "moved.py"
    source.write_text('def main() -> None:\n    s = "a"\n    t = s\n    print(s, t)\n' + GUARD)
    assert main(["mir", str(source)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("fn main\n")
    assert "bb0: {" in out


def test_a_missing_file_is_reported_as_cpython_does(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    missing = tmp_path / "missing.py"
    assert main(["check", str(missing)]) == 2
    assert capsys.readouterr().err == f"typethon: can't open file '{missing}': [Errno 2] No such file or directory\n"


def test_build_module_writes_an_extension_python_can_import(tmp_path: Path) -> None:
    source = tmp_path / "twice.py"
    source.write_text("def twice(n: int) -> int:\n    return 2 * n\n")
    assert main(["build", "--module", str(source)]) == 0
    got = run_importing("import twice\n\nprint(twice.twice(21))\n", tmp_path)
    assert got.stdout == "42\n"
    assert (tmp_path / f"twice{sysconfig.get_config_var('EXT_SUFFIX')}").exists()
