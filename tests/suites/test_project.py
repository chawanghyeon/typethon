import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from support import cache
from support.native import PANIC, TIMEOUT, build_extension, origin_of, run_as_module, run_importing, run_native

from typethon import driver
from typethon.cli import main
from typethon.diagnostics.errors import CompileError
from typethon.diagnostics.printed import render_json, render_text

PROJECTS = sorted((Path(__file__).parents[1] / "run" / "projects").glob("*/main.py"))
EXTENSIONS = [p for p in PROJECTS if not p.parent.name.startswith(("shared_", "all_", "file_", "module_", "http_"))]
REJECTED = sorted((Path(__file__).parents[1] / "ui" / "projects").glob("*/main.py"))
GUARD = '\n\nif __name__ == "__main__":\n    main()\n'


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
    check = driver.check_module if path.parent.name.startswith("extension_") else driver.check
    with pytest.raises(CompileError) as info:
        check(path.read_text(), origin_of(path))
    return info.value


@pytest.mark.parametrize("sanitize", [True, False], ids=["sanitized", "release"])
@pytest.mark.parametrize("path", PROJECTS, ids=lambda p: p.parent.name)
def test_a_program_of_several_files_prints_what_cpython_prints(path: Path, sanitize: bool, tmp_path: Path) -> None:
    want = cpython_script(path)
    got = run_native(path.read_text(), tmp_path, path.parent.name, sanitize, origin_of(path))
    assert (got.returncode, got.stderr) == (PANIC[want.returncode], want.stderr)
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
    assert capsys.readouterr().err == f"fixed 1 error in {tmp_path / 'util.py'}\n"


API = "from fastapi import FastAPI\n\napp = FastAPI()\n\n\n@app.get('/')\ndef root() -> int:\n    return 1\n"
SERVES = 'import uvicorn\n\n\ndef serve() -> None:\n    uvicorn.run("shop.api:app", port=8000)\n'


def test_an_app_that_a_text_names_is_imported(tmp_path: Path) -> None:
    (tmp_path / "shop").mkdir()
    (tmp_path / "shop" / "api.py").write_text(API)
    (tmp_path / "main.py").write_text(f"{SERVES}\n\nif __name__ == '__main__':\n    serve()\n")
    assert main(["check", "--fix", "--unsafe-fixes", str(tmp_path / "main.py")]) == 0
    fixed = (tmp_path / "main.py").read_text()
    assert "from shop.api import app\n" in fixed
    assert "    uvicorn.run(app, port=8000)\n" in fixed


def test_an_app_that_a_text_names_in_its_own_file_is_read_by_its_name(tmp_path: Path) -> None:
    (tmp_path / "shop").mkdir()
    (tmp_path / "shop" / "api.py").write_text(SERVES.replace("\n\n\ndef", f"\n{API}\n\ndef"))
    calls = "from shop.api import serve\n\n\nif __name__ == '__main__':\n    serve()\n"
    (tmp_path / "main.py").write_text(calls)
    assert main(["check", "--fix", "--unsafe-fixes", str(tmp_path / "main.py")]) == 0
    fixed = (tmp_path / "shop" / "api.py").read_text()
    assert "    uvicorn.run(app, port=8000)\n" in fixed
    assert "import app" not in fixed


@pytest.mark.parametrize("mark", ["pyproject.toml", ".git"])
@pytest.mark.parametrize("linked", [True, False])
def test_a_file_of_another_project_is_not_fixed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], mark: str, linked: bool
) -> None:
    app = tmp_path / "app"
    lib = tmp_path / "vendor" / "lib" if linked else app / "lib"
    lib.mkdir(parents=True)
    app.mkdir(exist_ok=True)
    (app / "pyproject.toml").touch()
    (lib / mark).touch()
    if linked:
        (app / "lib").symlink_to(lib)
    broken = "def one() -> int:\n    return math.floor(1.5)\n"
    (lib / "util.py").write_text(broken)
    (app / "near.py").write_text(broken)
    calls = "    print(util.one(), near.one(), math.pi)\n"
    (app / "main.py").write_text(f"import near\nfrom lib import util\n\n\ndef main() -> None:\n{calls}{GUARD}")
    assert main(["check", "--fix", str(app / "main.py")]) == 1
    assert (lib / "util.py").read_text() == broken
    assert (app / "near.py").read_text() == f"import math\n{broken}"
    err = capsys.readouterr().err
    assert err.startswith(f"fixed 2 errors in {app / 'near.py'}, {app / 'main.py'}\nerror[missing-import]: ")
    told = f"not fixed: {app / 'lib' / 'util.py'} belongs to another project; run `typethon check --fix` on it there"
    assert err.endswith(f"\n1 error\n{told}\n")


def test_a_linked_folder_without_a_project_is_not_fixed(tmp_path: Path) -> None:
    (tmp_path / "app").mkdir()
    (tmp_path / "vendor").mkdir()
    (tmp_path / "app" / "lib").symlink_to(tmp_path / "vendor")
    broken = "def one() -> int:\n    return math.floor(1.5)\n"
    (tmp_path / "vendor" / "util.py").write_text(broken)
    path = tmp_path / "app" / "main.py"
    path.write_text("from lib import util\n\n\ndef main() -> None:\n    print(util.one())\n" + GUARD)
    assert main(["check", "--fix", str(path)]) == 1
    assert (tmp_path / "vendor" / "util.py").read_text() == broken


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
    assert capsys.readouterr().err == f"fixed 1 error in {tmp_path / 'util.py'}\n"


def test_a_type_of_a_file_that_loads_this_one_is_imported_for_types_only(tmp_path: Path) -> None:
    folder = tmp_path / "project"
    shutil.copytree(Path(__file__).parents[1] / "ui" / "projects" / "types_from_a_file_that_loads_it", folder)
    path = folder / "main.py"
    assert main(["check", "--fix", str(path)]) == 0
    line = (folder / "shop" / "line.py").read_text()
    assert "if TYPE_CHECKING:\n    from shop.cart import Cart\n" in line
    assert "def show(self, cart: Cart) -> None:" in line
    done = subprocess.run([sys.executable, path], capture_output=True, text=True, check=False, timeout=TIMEOUT)
    assert (done.returncode, done.stdout) == (0, run_native(path.read_text(), tmp_path, origin=origin_of(path)).stdout)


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


NESTED = """def run() -> None:
    from . import tool as t

    print(t.twice(4))


def load() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    print(load_dotenv("none.env"))


def more() -> None:
    try:
        from .gone import twice
    except ImportError:
        print("gone")
        return
    print(twice(3))
"""
MOVED = """from . import tool as t
def run() -> None:

    print(t.twice(4))


def load() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    print(load_dotenv("none.env"))


def more() -> None:
    try:
        from .gone import twice
    except ImportError:
        print("gone")
        return
    print(twice(3))
"""


def test_an_import_inside_a_function_moves_to_the_top_of_its_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("")
    (tmp_path / "pkg" / "tool.py").write_text("print('tool')\n\n\ndef twice(n: int) -> int:\n    return 2 * n\n")
    (tmp_path / "pkg" / "cli.py").write_text(NESTED)
    calls = "\n".join(f"    cli.{name}()" for name in ("run", "load", "more"))
    (tmp_path / "main.py").write_text(f"from pkg import cli\n\n\ndef main() -> None:\n{calls}\n{GUARD}")
    assert main(["check", "--fix", "--unsafe-fixes", str(tmp_path / "main.py")]) == 0
    assert (tmp_path / "pkg" / "cli.py").read_text() == MOVED
    assert capsys.readouterr().err == f"fixed 1 error in {tmp_path / 'pkg' / 'cli.py'}\n"
