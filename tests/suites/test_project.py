import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from support import cache
from support.native import PANIC, TIMEOUT, build_extension, run_as_module, run_importing, run_native

from typethon import driver
from typethon.cli import main
from typethon.diagnostics.errors import CompileError, render_json, render_text
from typethon.resolve.project import Origin

PROJECTS = sorted((Path(__file__).parents[1] / "run" / "projects").glob("*/main.py"))
EXTENSIONS = [p for p in PROJECTS if not p.parent.name.startswith("shared_")]
REJECTED = sorted((Path(__file__).parents[1] / "ui" / "projects").glob("*/main.py"))
GUARD = '\n\nif __name__ == "__main__":\n    main()\n'


def origin_of(path: Path) -> Origin:
    return Origin(path, path.resolve().parent, label=path.name, prefix=Path())


def cpython_script(path: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}

    def run() -> subprocess.CompletedProcess[str]:
        command = [sys.executable, path.name]
        return subprocess.run(
            command, cwd=path.parent, env=env, check=False, capture_output=True, text=True, timeout=TIMEOUT
        )

    held = cache.digest_files(path.parent.rglob("*"), path.parent)
    return cache.observed("cpython", (cache.host(), path.name, held), run)


def rejected(path: Path) -> CompileError:
    with pytest.raises(CompileError) as info:
        driver.check(path.read_text(), origin_of(path))
    return info.value


@pytest.mark.parametrize("sanitize", [True, False], ids=["sanitized", "release"])
@pytest.mark.parametrize("path", PROJECTS, ids=lambda p: p.parent.name)
def test_a_program_of_several_files_prints_what_cpython_prints(path: Path, sanitize: bool, tmp_path: Path) -> None:
    want = cpython_script(path)
    got = run_native(path.read_text(), tmp_path, path.parent.name, sanitize, origin_of(path))
    assert (got.returncode, got.stderr) == (PANIC[want.returncode], want.stderr if want.returncode else "")
    assert got.stdout == want.stdout


@pytest.mark.parametrize("path", EXTENSIONS, ids=lambda p: p.parent.name)
def test_a_project_builds_as_one_extension_module(path: Path, tmp_path: Path) -> None:
    got = run_as_module(path, tmp_path, origin_of(path))
    assert (got.returncode, got.stderr, got.stdout) == (0, "", cpython_script(path).stdout)


@pytest.mark.parametrize("path", REJECTED, ids=lambda p: p.parent.name)
def test_rejected_project_gives_the_expected_error(path: Path, bless: bool) -> None:
    error = rejected(path)
    got = render_text(error.diagnostics, path.read_text(), path.name, error.files)
    if bless:
        path.with_suffix(".err").write_text(got)
    assert got == path.with_suffix(".err").read_text()


def test_each_error_names_the_file_it_is_in(tmp_path: Path) -> None:
    (tmp_path / "main.py").write_text("import util\n\n\ndef main() -> None:\n    print(util.one())\n" + GUARD)
    (tmp_path / "util.py").write_text('def one() -> int:\n    return 1 + "a"\n')
    path = tmp_path / "main.py"
    error = rejected(path)
    found = json.loads(render_json(error.diagnostics, path.read_text(), "main.py", error.files))
    assert [d["file"] for d in found] == ["util.py"]
    assert found[0]["start"] == {"line": 2, "column": 12}


def test_a_fix_in_another_file_is_written_to_that_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "main.py").write_text("import util\n\n\ndef main() -> None:\n    print(util.one())\n" + GUARD)
    (tmp_path / "util.py").write_text("def one() -> int:\n    return math.floor(1.5)\n")
    assert main(["check", "--fix", str(tmp_path / "main.py")]) == 0
    assert (tmp_path / "util.py").read_text() == "import math\ndef one() -> int:\n    return math.floor(1.5)\n"
    assert capsys.readouterr().err == "fixed 1 error\n"


def test_a_helper_that_never_returns_is_annotated_in_its_own_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = Path(__file__).parents[1] / "ui" / "projects" / "helper_never_returns"
    for name in ("main.py", "util.py"):
        (tmp_path / name).write_text((folder / name).read_text())
    assert main(["check", "--fix", str(tmp_path / "main.py")]) == 0
    fixed = (folder / "util.py").read_text().replace("-> None", "-> NoReturn")
    assert (tmp_path / "util.py").read_text() == "from typing import NoReturn\n" + fixed
    assert (tmp_path / "main.py").read_text() == (folder / "main.py").read_text()
    assert capsys.readouterr().err == "fixed 1 error\n"


def test_a_package_folder_is_built_into_an_extension_in_the_project(tmp_path: Path) -> None:
    package = tmp_path / "pkg"
    package.mkdir()
    (package / "__init__.py").write_text("from .inner import twice\n")
    (package / "inner.py").write_text("def twice(n: int) -> int:\n    return n * 2\n")
    (tmp_path / "top.py").write_text(
        'from pkg import twice\n\n__all__ = ["run"]\n\n\ndef run(n: int) -> int:\n    return twice(n)\n'
    )
    build_extension((tmp_path / "top.py").read_text(), tmp_path, "top", origin_of(tmp_path / "top.py"))
    got = run_importing("import top\n\nprint(top.run(4))\n", tmp_path)
    assert (got.returncode, got.stderr, got.stdout) == (0, "", "8\n")


def test_all_of_a_program_may_list_an_imported_module(tmp_path: Path) -> None:
    listed = "import util\n\n__all__ = [{names}]\n\n\ndef main() -> None:\n    print(util.one())\n" + GUARD
    (tmp_path / "util.py").write_text("def one() -> int:\n    return 1\n")
    (tmp_path / "main.py").write_text(listed.format(names='"main", "util"'))
    driver.check((tmp_path / "main.py").read_text(), origin_of(tmp_path / "main.py"))
    (tmp_path / "main.py").write_text(listed.format(names='"main", "other"'))
    [missing] = rejected(tmp_path / "main.py").diagnostics
    assert missing.message == "`other` in `__all__` is not defined at the top level of the module"
