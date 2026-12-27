import json
import zipfile
from pathlib import Path

import pytest
from support.native import run_importing, write_files
from support.wheels import entered, unpacked

from typethon import backend
from typethon.cli import main
from typethon.diagnostics.errors import CompileError
from typethon.manifest import build_key, found

LIBRARY = {
    "pyproject.toml": (
        '[project]\nname = "shapes"\nversion = "1.0"\n\n'
        '[tool.typethon]\nmodules = ["src/shapes/area.py", "src/shapes/box.py", "src/shapes/far.py"]\n'
    ),
    "src/shapes/__init__.py": "",
    "src/shapes/plain.py": "import antigravity\n",
    "src/shapes/area.py": """from typethon import inout

UNIT = "cm"


def scale(xs: inout[list[int]], k: int) -> None:
    for i in range(len(xs)):
        xs[i] *= k
""",
    "src/shapes/box.py": """from dataclasses import dataclass
from typing import Self

from typethon import inout, own

from .area import UNIT


@dataclass
class Box:
    items: list[str]

    def add(self: inout[Self], item: str) -> None:
        self.items.append(item + UNIT)


def boxed(items: own[list[str]]) -> Box:
    return Box(items)
""",
    "src/shapes/far.py": "from shared.sums import one\n\n\ndef two() -> int:\n    return one() + one()\n",
    "src/shared/sums.py": "def one() -> int:\n    return 1\n",
}
PROGRAM = """from shapes.area import scale
from shapes.box import boxed


def main() -> None:
    xs = [1, 2]
    scale(xs, 3)
    box = boxed(["a"])
    box.add("b")
    print(xs, box)


if __name__ == "__main__":
    main()
"""
READ = ["shapes/__init__.py", "shapes/area.py", "shapes/box.py"]
SETTINGS = '[project]\nname = "app"\nversion = "1"\n\n[tool.typethon]\nmodules = ["use.py"]\n'


@pytest.fixture
def site(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    entered(tmp_path, monkeypatch, LIBRARY)
    folder = unpacked(tmp_path).rename(tmp_path / "site-packages")
    monkeypatch.syspath_prepend(str(folder))
    (tmp_path / "app").mkdir()
    monkeypatch.chdir(tmp_path / "app")
    return folder


def rejected(capsys: pytest.CaptureFixture[str], source: str, *options: str) -> str:
    Path("main.py").write_text(source)
    assert main(["check", *options, "main.py"]) == 1
    return capsys.readouterr().err


def built(tmp_path: Path, source: str) -> tuple[Path, Path]:
    app = tmp_path / "app"
    write_files(app, {"pyproject.toml": SETTINGS, "use.py": source})
    return app, backend.build_module(found(app, "use.py"), tmp_path / "out")


def test_a_program_is_compiled_with_the_source_of_an_installed_package(
    site: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    Path("main.py").write_text(PROGRAM)
    assert main(["run", "main.py"]) == 0
    assert capfd.readouterr() == ("[3, 6] Box(items=['a', 'bcm'])\n", "")
    assert json.loads((site / "shapes-1.0.dist-info" / "typethon.json").read_text()) == {"": READ}


def test_an_editable_install_names_the_folder_of_the_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    project = entered(tmp_path, monkeypatch, LIBRARY)
    with zipfile.ZipFile(tmp_path / backend.build_editable(str(tmp_path))) as wheel:
        wheel.extractall(tmp_path / "site")
    monkeypatch.syspath_prepend(str(tmp_path / "site"))
    write_files(tmp_path / "app", {"main.py": PROGRAM})
    source = project / "src" / "shapes" / "area.py"
    source.write_text(source.read_text().replace('"cm"', '"mm"'))
    assert main(["run", str(tmp_path / "app" / "main.py")]) == 0
    assert capfd.readouterr().out == "[3, 6] Box(items=['a', 'bmm'])\n"


def test_the_contract_of_an_installed_function_is_checked(site: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = "from shapes.area import scale\n\n\ndef twice(xs: list[int]) -> None:\n    scale(xs, 2)\n"
    err = rejected(capsys, source, "--module")
    assert err.startswith("error[readonly-parameter]")
    assert "--> main.py:" in err


@pytest.mark.parametrize(("name", "options"), [("plain", ()), ("far", ()), ("missing", ()), ("missing", ("--module",))])
def test_a_module_that_is_not_shipped_as_typethon_is_refused(
    site: Path, capsys: pytest.CaptureFixture[str], name: str, options: tuple[str, ...]
) -> None:
    err = rejected(capsys, f"import shapes.{name}\n\n\ndef main() -> None:\n    pass\n", *options)
    message = f"`shapes.{name}` is not a typethon module of the installed package `shapes`"
    assert err.startswith(f"error[unresolved-import]: {message}\n")


def test_a_module_calls_the_python_files_of_an_installed_package(site: Path, tmp_path: Path) -> None:
    (site / "shapes" / "plain.py").write_text("def size(xs):\n    return len(xs)\n")
    used = "import shapes.plain\n\n\ndef count() -> int:\n    n: int = shapes.plain.size([1, 2])\n    return n\n"
    made = built(tmp_path, used)[1]
    caller = f"import sys\nsys.path.append({str(site)!r})\nimport use\nprint(use.count())\n"
    got = run_importing(caller, made.parent)
    assert (got.stdout, got.stderr) == ("2\n", "")


def test_a_fix_leaves_an_installed_package_as_it_is(site: Path, capsys: pytest.CaptureFixture[str]) -> None:
    area = site / "shapes" / "area.py"
    broken = area.read_text().replace("inout[list[int]]", "list[int]")
    area.write_text(broken)
    err = rejected(capsys, PROGRAM, "--fix")
    assert f"not fixed: {area} belongs to another project" in err
    assert area.read_text() == broken


def test_a_module_uses_an_installed_package_and_cannot_give_python_its_class(
    site: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    used = "from shapes.box import boxed\n\n\ndef count() -> int:\n    return len(boxed(['a']).items)\n"
    app, made = built(tmp_path, used)
    monkeypatch.chdir(made.parent)
    got = run_importing("import use\nprint(use.count())\n", made.parent)
    assert (got.stdout, got.stderr) == ("1\n", "")
    given = "from shapes.box import Box, boxed\n\n\ndef box() -> Box:\n    return boxed(['a'])\n"
    write_files(app, {"use.py": given})
    with pytest.raises(CompileError, match="this class would be two classes") as raised:
        backend.build_module(found(app, "use.py"), tmp_path / "again")
    fix = raised.value.diagnostics[0].fix
    assert fix is not None
    assert "take and return a class of this file" in fix.message


def test_a_module_is_built_again_when_the_installed_package_changes(site: Path, tmp_path: Path) -> None:
    app = tmp_path / "app"
    write_files(app, {"pyproject.toml": SETTINGS, "use.py": "from shapes.area import scale\n"})
    group = [found(app, "use.py")]
    before = build_key(group)
    area = site / "shapes" / "area.py"
    area.write_text(area.read_text().replace("cm", "mm"))
    assert build_key(group) != before
