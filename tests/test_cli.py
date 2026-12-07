import sysconfig
from pathlib import Path

import pytest
from native import GUARD, run_importing

from typethon import driver
from typethon.cli import main

VALID = "def main() -> None:\n    print(1)\n" + GUARD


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


@pytest.mark.parametrize(
    ("stem", "suggested"),
    [("my-mod", "my_mod"), ("2fast", "_2fast"), ("a.b", "a_b"), ("class", "class_"), ("café", "caf_")],
)
def test_a_module_python_cannot_import_by_its_name_is_refused(
    stem: str, suggested: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / f"{stem}.py"
    source.write_text("def twice(n: int) -> int:\n    return 2 * n\n")
    assert main(["build", "--module", str(source)]) == 1
    assert capsys.readouterr().err == (
        f"typethon: `{stem}` cannot name a module: Python imports a module by an identifier, such as `{suggested}`\n"
    )


@pytest.mark.parametrize(
    ("name", "flags"), [("prog", []), ("prog.py", ["-o", "prog.py"]), ("prog.c", []), ("mod.c", ["--module"])]
)
def test_build_never_writes_over_its_source(
    name: str, flags: list[str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / name
    source.write_text(VALID)
    paths = [str(tmp_path / f) if f.endswith(".py") else f for f in flags]
    assert main(["build", str(source), *paths]) == 1
    assert capsys.readouterr().err == f"typethon: building would overwrite the source file '{source}'; pass -o\n"
    assert source.read_text() == VALID


def test_c_code_the_c_compiler_rejects_is_an_internal_compiler_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "prog.py"
    source.write_text(VALID)
    monkeypatch.setattr(driver, "to_c", lambda _: "int main(void) { return missing; }\n")
    assert main(["build", str(source)]) == 101
    err = capsys.readouterr().err
    assert err.startswith(f"typethon: internal compiler error: the C compiler rejected {tmp_path / 'prog.c'}:\n")
    assert "missing" in err
