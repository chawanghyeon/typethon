import json
import shutil
import subprocess
import sys
import sysconfig
from importlib.metadata import version
from pathlib import Path

import pytest
from support.native import GUARD, run_importing

from typethon import driver, manifest
from typethon.cli import main
from typethon.codegen.headers import CProgram
from typethon.diagnostics.codes import Code, explanation, summary
from typethon.diagnostics.errors import Applicability, Diagnostic, Edit, Fix, Span, UsageError, apply_fixes_to

VALID = "def main() -> None:\n    print(1)\n" + GUARD


def test_check_reports_syntax_error_with_line(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "bad.py"
    source.write_text("def main() -> None:\n    x = (\n")
    assert main(["check", str(source)]) == 1
    assert capsys.readouterr().err == (
        f"error[invalid-syntax]: '(' was never closed\n --> {source}:2:9\n"
        "  |\n2 |     x = (\n  |         ^\n\n1 error\n"
    )


def test_json_lists_each_error_with_columns_counted_in_characters(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "wide.py"
    source.write_text('def main() -> None:\n    print("가", 1 + "a")\n' + GUARD)
    assert main(["check", "--format", "json", str(source)]) == 1
    assert json.loads(capsys.readouterr().out) == [
        {
            "code": "unsupported-operator",
            "message": "unsupported operand types int and str",
            "file": str(source),
            "start": {"line": 2, "column": 16},
            "end": {"line": 2, "column": 23},
            "notes": [],
            "fix": {
                "message": "`+` joins two texts; write the number as one: `str(1)`",
                "applicability": "display",
                "edits": [],
            },
        }
    ]


def test_check_module_reports_what_python_cannot_call(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "mod.py"
    source.write_text("from typethon import inout\n\n\ndef grow(n: inout[int]) -> None:\n    n += 1\n")
    assert main(["check", str(source)]) == 1
    assert capsys.readouterr().err.startswith("error[invalid-entry-point]: ")
    assert main(["check", "--module", str(source)]) == 1
    assert capsys.readouterr().err.startswith("error[invalid-export]: `grow` cannot be called from Python")


UNFIXED = "from typing import List\n\n\ndef main() -> None:\n    xs: List[int] = []\n"
UNFIXED += "    n = [xs]\n    print(n, xs)\r\n"


FIXED = UNFIXED.replace("from typing import List\n", "").replace("List[int]", "list[int]")


def test_fix_applies_only_safe_fixes_and_reports_what_is_left(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "prog.py"
    source.write_bytes(UNFIXED.encode())
    assert main(["check", "--fix", str(source)]) == 1
    assert source.read_bytes().decode() == FIXED + GUARD
    err = capsys.readouterr().err
    assert err.startswith(f"fixed 2 errors in {source}\nerror[moved-value]: `xs` is used after it was moved\n")
    assert f"--> {source}:6:14\n  |\n" in err
    assert "= help: keep a copy: `xs.copy()` (unsafe fix)\n" in err


def test_unsafe_fixes_apply_the_rest(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "prog.py"
    source.write_bytes(UNFIXED.encode())
    assert main(["check", "--fix", "--unsafe-fixes", str(source)]) == 0
    assert source.read_bytes().decode() == FIXED.replace("n = [xs]", "n = [xs.copy()]") + GUARD
    assert capsys.readouterr().err == f"fixed 3 errors in {source}\n"


CHAINED = """class Stack:
    def __init__(self) -> None:
        self.items: list[int] = []

    def add(self, n: int) -> None:
        self.items.append(n)

    def add_twice(self, n: int) -> None:
        self.add(n)
        self.add(n)


def fill(stack: Stack) -> None:
    stack.add_twice(3)


def filled(stack: Stack) -> Stack:
    fill(stack)
    return stack


def main() -> None:
    print(filled(Stack()).items)
"""


def test_fix_writes_the_contract_of_every_function_on_the_way_to_a_change(tmp_path: Path) -> None:
    source = tmp_path / "prog.py"
    source.write_text(CHAINED + GUARD)
    assert main(["check", "--fix", str(source)]) == 0
    fixed = source.read_text()
    assert [line.strip() for line in fixed.splitlines() if "inout[" in line] == [
        "def add(self: inout[Self], n: int) -> None:",
        "def add_twice(self: inout[Self], n: int) -> None:",
        "def fill(stack: inout[Stack]) -> None:",
        "def filled(stack: inout[Stack]) -> borrow[Stack]:",
    ]
    assert fixed.count("from typethon import inout\n") == fixed.count("from typing import Self\n") == 1


TESTED = """class Element:
    def __init__(self) -> None:
        self.children = []

    def add(self, child):
        self.children.append(child)

    def text(self) -> str:
        return "".join(child if isinstance(child, str) else child.text() for child in self.children)


def main() -> None:
    stack = [Element(), Element()]
    stack[-1].add("inner")
    done = stack.pop()
    stack[-1].add(done)
    print(stack[-1].text())
"""


def test_a_run_keeps_a_test_whose_answer_follows_from_a_type_it_wrote(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "prog.py"
    source.write_text(TESTED + GUARD)
    assert main(["check", "--fix", "--unsafe-fixes", str(source)]) == 1
    assert "isinstance(child, str)" in source.read_text()
    kept = "kept 1 test that has one answer by a type written now: check that type first\n"
    assert kept in capsys.readouterr().err


@pytest.mark.parametrize(
    "line, first, second",
    [("code@ = 1\n", ": float", ": str"), ("def f()@: ...\n", " -> int", " -> str"), ("code: @T]\n", "inout[", "own[")],
)
def test_a_place_gets_one_type_in_a_round_of_fixes(line: str, first: str, second: str) -> None:
    place = Span(1, line.index("@"), 1, line.index("@"))
    fixes = [Fix(text, Applicability.SAFE, (Edit(place, text),)) for text in (first, second, first)]
    found = [Diagnostic(Code.MISSING_ANNOTATION, fix.message, place, (), fix) for fix in fixes]
    assert apply_fixes_to([line.replace("@", "")], found, unsafe=False) == ([line.replace("@", first)], 2)


def test_a_future_import_stands_before_the_other_lines_of_its_round() -> None:
    place, lines = Span(1, 0, 1, 0), ["from typethon import own\n", "from __future__ import annotations\n"]
    fixes = [Fix(line, Applicability.SAFE, (Edit(place, line),)) for line in lines]
    found = [Diagnostic(Code.MISSING_IMPORT, fix.message, place, (), fix) for fix in fixes]
    assert apply_fixes_to(["code = 1\n"], found, unsafe=False) == ([f"{lines[1]}{lines[0]}code = 1\n"], 2)


def test_explain_prints_the_explanation_of_a_code(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["explain", "moved-value"]) == 0
    assert capsys.readouterr().out == explanation(Code.MOVED_VALUE)


def test_explain_without_a_code_lists_every_code_with_its_first_sentence(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["explain"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == len(Code)
    assert lines[0] == f"invalid-syntax            {summary(Code.INVALID_SYNTAX)}"
    assert lines[4] == f"invalid-entry-point       {summary(Code.INVALID_ENTRY_POINT)}"


def test_explain_rejects_an_unknown_code(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["explain", "E0382"]) == 1
    assert capsys.readouterr().err == "typethon: unknown error code `E0382`; `typethon explain` lists them\n"


def test_json_of_a_valid_program_is_an_empty_list(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "ok.py"
    source.write_text(VALID)
    assert main(["check", "--format", "json", str(source)]) == 0
    assert json.loads(capsys.readouterr().out) == []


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
    monkeypatch.setattr(driver, "to_c", lambda *_: CProgram("int main(void) { return missing; }\n"))
    assert main(["build", str(source)]) == 101
    err = capsys.readouterr().err
    assert err.startswith(f"typethon: internal compiler error: the C compiler rejected {tmp_path / 'prog.c'}:\n")
    assert "missing" in err


def test_a_c_compiler_that_is_not_there_is_named_with_how_to_install_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "prog.py"
    source.write_text(VALID)
    monkeypatch.setenv("CC", "no-such-cc")
    assert main(["build", str(source)]) == 1
    err = capsys.readouterr().err
    assert err == f"typethon: the C compiler `no-such-cc` cannot run: No such file or directory; {driver.NO_COMPILER}\n"


def test_another_c_compiler_stands_in_for_the_one_python_was_built_with(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CC", raising=False)
    monkeypatch.setattr(manifest.sysconfig, "get_config_var", lambda _: "gone-cc -pthread")
    monkeypatch.setattr(manifest.shutil, "which", lambda name: f"/usr/bin/{name}" if name == "clang" else None)
    assert manifest.c_compiler() == ["clang"]


@pytest.mark.parametrize(
    ("said", "named"),
    [
        ("ld: library 'sqlite3' not found\n", "library 'sqlite3' not found"),
        ("/usr/bin/ld: cannot find -lz: No such file or directory\n", "cannot find -lz"),
        ("prog.c:9:10: fatal error: zlib.h: No such file or directory\n", "zlib.h: No such file or directory"),
        ("prog.c:9:10: fatal error: 'sqlite3.h' file not found\n", "'sqlite3.h' file not found"),
    ],
)
def test_a_library_of_the_system_that_is_missing_is_no_bug_of_the_compiler(
    said: str, named: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fails = tmp_path / "cc"
    fails.write_text(f"#!/bin/sh\ncat >&2 <<'END'\n{said}END\nexit 1\n")
    fails.chmod(0o755)
    monkeypatch.setenv("CC", str(fails))
    with pytest.raises(UsageError) as raised:
        driver.compile_c(CProgram(""), tmp_path / "prog.c", [], tmp_path / "prog")
    assert str(raised.value) == f"the C compiler does not find {named!r}: {driver.NO_LIBRARY}"


WIDE_USAGE = """import argparse


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("search_keyword")
    parser.add_argument("--number", type=int, default=20)
    parser.add_argument("--first", metavar="PATH")
    parser.add_argument("--second", metavar="PATH")
    print(parser.parse_args().search_keyword)
"""


def test_usage_wraps_for_the_name_of_the_executable(tmp_path: Path) -> None:
    source, built = tmp_path / "source.py", tmp_path / "built"
    source.write_text(WIDE_USAGE + GUARD)
    driver.build(WIDE_USAGE + GUARD, built)
    for name in ["p", "main.py", "a_long_name_of_a_program", "n" * 55]:
        texts: list[str] = []
        for start, kept in (([], built), ([sys.executable], source)):
            named = tmp_path / f"of_{kept.stem}" / name
            named.parent.mkdir(exist_ok=True)
            shutil.copy(kept, named)
            shown = subprocess.check_output([*start, str(named), "--help"], text=True, env={"COLUMNS": "80"})
            texts.append(shown)
        assert texts[0] == texts[1] != ""


def test_the_version_is_the_one_of_the_package(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stopped:
        main(["--version"])
    assert stopped.value.code == 0
    assert capsys.readouterr().out == f"typethon {version('typethon')}\n"
