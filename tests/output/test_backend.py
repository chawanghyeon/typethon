import base64
import hashlib
import platform
import re
import subprocess
import sys
import sysconfig
import tarfile
import zipfile
from pathlib import Path

import pytest
from packaging.metadata import Metadata, parse_email
from support.native import macos_minimum, run_importing
from support.wheels import entered, unpacked

from typethon import backend
from typethon.diagnostics.errors import CompileError

PYPROJECT = """[project]
name = "My-Proj"
version = "0.1.0"
description = "A demo"
readme = "README.md"
requires-python = ">=3.11"
dependencies = ["attrs>=21", "rich"]

[project.scripts]
myproj-hello = "myproj.cli:main"

[build-system]
requires = ["typethon"]
build-backend = "typethon.backend"

[tool.typethon]
modules = ["src/myproj/fast.py"]
"""

FAST = """from dataclasses import dataclass


@dataclass
class Item:
    name: str
    count: int = 1


def total(items: list[Item]) -> int:
    t = 0
    for item in items:
        t += item.count
    return t
"""

FILES = {
    "pyproject.toml": PYPROJECT,
    "README.md": "# Demo\n",
    "src/myproj/__init__.py": 'from myproj.fast import total\n\n__all__ = ["total"]\n',
    "src/myproj/cli.py": "def main() -> None:\n    print('hello')\n",
    "src/myproj/fast.py": FAST,
    "src/myproj/data.txt": "x\n",
    "src/myproj/fast.json": "{}\n",
    "src/myproj/__pycache__/cli.cpython-311.pyc": "",
    "src/myproj/cli.pyc": "",
    "src/myproj/.DS_Store": "",
    "src/myproj/.mypy_cache/cache.json": "",
    "tests/test_fast.py": "",
}

METADATA = """Metadata-Version: 2.4
Name: My-Proj
Version: 0.1.0
Summary: A demo
Requires-Python: >=3.11
Requires-Dist: attrs>=21
Requires-Dist: rich
Description-Content-Type: text/markdown

# Demo
"""

CALLER = "import myproj\nfrom myproj import fast\n\n"
CALLER += "print(myproj.total([fast.Item('a', 2), fast.Item('b')]), fast.Item('c'))\n"
VERSION = f"{sys.version_info.major}{sys.version_info.minor}"
TAG = backend.tag()
SUFFIX = sysconfig.get_config_var("EXT_SUFFIX")


def recorded_hash(data: bytes) -> str:
    digest = hashlib.sha256(data).digest()
    return "sha256=" + base64.urlsafe_b64encode(digest).decode().rstrip("=")


def built_for(module: Path) -> str:
    if sys.platform != "darwin":
        return sysconfig.get_platform().replace("-", "_").replace(".", "_")
    major, minor = (macos_minimum(module, platform.machine()) + ".0").split(".")[:2]
    archs = subprocess.run(["lipo", "-archs", str(module)], capture_output=True, text=True, check=True).stdout.split()
    return f"macosx_{major}_{minor}_{'_'.join(archs)}"


@pytest.mark.parametrize("interpreter", [None, ("10.9", "macosx-10.9-universal2")], ids=["running", "universal2"])
def test_a_wheel_is_tagged_with_the_platform_its_module_is_built_for(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, interpreter: tuple[str, str] | None
) -> None:
    if interpreter is not None:
        if sys.platform != "darwin":
            pytest.skip("a universal2 interpreter runs only on macOS")
        monkeypatch.setitem(sysconfig.get_config_vars(), "MACOSX_DEPLOYMENT_TARGET", interpreter[0])
        monkeypatch.setattr(sysconfig, "get_platform", lambda: interpreter[1])
    entered(tmp_path, monkeypatch, FILES)
    name = backend.build_wheel(str(tmp_path / "dist"))
    with zipfile.ZipFile(tmp_path / "dist" / name) as wheel:
        module = Path(wheel.extract(f"myproj/fast{SUFFIX}", tmp_path / "site"))
    assert name.removesuffix(".whl").split("-")[-1] == built_for(module)


def test_a_module_reads_the_version_of_the_project_it_is_packed_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = 'from importlib.metadata import version\n\n\ndef release() -> str:\n    return version("my_proj")\n'
    entered(tmp_path, monkeypatch, {**FILES, "src/myproj/fast.py": source, "src/myproj/__init__.py": ""})
    caller = "from myproj.fast import release\n\nprint(release())\n"
    assert run_importing(caller, unpacked(tmp_path)).stdout == "0.1.0\n"


RUN_ONCE = {
    "src/myproj/__init__.py": "import sys\n\nsys.stdout.write('package loads\\n')\n",
    "src/myproj/pure.py": "def twice(n: int) -> int:\n    return n * 2\n",
    "src/myproj/fast.py": "from myproj import pure\n\n\ndef get() -> int:\n    return pure.twice(3)\n",
}


def test_a_package_that_python_ran_is_not_run_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = entered(tmp_path, monkeypatch, {**FILES, **RUN_ONCE})
    caller = "from myproj import fast\n\nprint(fast.get())\n"
    got, want = (run_importing(caller, path).stdout for path in (unpacked(tmp_path), root / "src"))
    assert got == want == "package loads\n6\n"


def test_a_wheel_cannot_settle_whether_a_package_is_installed_where_it_is_used(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    source = "try:\n    import nowhere\nexcept ImportError:\n    FAST = False\n\n\ndef one() -> int:\n    return 1\n"
    entered(tmp_path, monkeypatch, {**FILES, "src/myproj/fast.py": source, "src/myproj/__init__.py": ""})
    with pytest.raises(CompileError):
        backend.build_wheel(str(tmp_path / "dist"))
    assert capsys.readouterr().err == (
        "error[unresolved-import]: `nowhere` may be installed where the wheel is used, so CPython runs this import and "
        "not the `except`, and typethon has no `nowhere`\n"
        " --> src/myproj/fast.py:2:5\n  |\n2 |     import nowhere\n  |     ^^^^^^^^^^^^^^\n"
        "  = help: keep what the `except` does (unsafe fix)\n\n1 error\n"
    )


def test_build_wheel_holds_the_compiled_module_its_stub_and_the_rest_of_the_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = entered(tmp_path, monkeypatch, FILES)
    name = backend.build_wheel(str(tmp_path / "dist"))
    assert name == f"my_proj-0.1.0-{TAG}.whl"
    with zipfile.ZipFile(tmp_path / "dist" / name) as wheel:
        assert sorted(wheel.namelist()) == [
            "my_proj-0.1.0.dist-info/METADATA",
            "my_proj-0.1.0.dist-info/RECORD",
            "my_proj-0.1.0.dist-info/WHEEL",
            "my_proj-0.1.0.dist-info/entry_points.txt",
            "my_proj-0.1.0.dist-info/typethon.json",
            "myproj/__init__.py",
            "myproj/cli.py",
            "myproj/data.txt",
            f"myproj/fast{SUFFIX}",
            "myproj/fast.json",
            "myproj/fast.py",
            "myproj/fast.pyi",
            "myproj/py.typed",
        ]
        assert wheel.read("my_proj-0.1.0.dist-info/METADATA").decode() == METADATA
        assert wheel.read("my_proj-0.1.0.dist-info/WHEEL").decode() == (
            f"Wheel-Version: 1.0\nGenerator: typethon\nRoot-Is-Purelib: false\nTag: {TAG}\n"
        )
        assert wheel.read("my_proj-0.1.0.dist-info/entry_points.txt").decode() == (
            "[console_scripts]\nmyproj-hello = myproj.cli:main\n"
        )
        rows = [line.split(",") for line in wheel.read("my_proj-0.1.0.dist-info/RECORD").decode().splitlines()]
        assert ["my_proj-0.1.0.dist-info/RECORD", "", ""] in rows
        assert all(r[1:] == [recorded_hash(wheel.read(r[0])), str(len(wheel.read(r[0])))] for r in rows if r[1])
        wheel.extractall(tmp_path / "site")
    got, want = run_importing(CALLER, tmp_path / "site"), run_importing(CALLER, project / "src")
    assert (got.stdout, got.stderr) == (want.stdout, "")
    assert want.stdout == "3 Item(name='c', count=1)\n"


PUBLISHED = """[project]
name = "My-Proj"
version = "0.1.0"
readme = {file = "README.md", content-type = "text/plain"}
license = "MIT OR Apache-2.0"
license-files = ["LICENSE*", "vendored/**/COPYING"]
authors = [{name = "Kim, A", email = "a@example.com"}, {name = "B"}, {name = "C"}]
maintainers = [{email = "m@example.com"}]
keywords = ["fast", "typed"]
classifiers = ["Programming Language :: Python :: 3", "Typing :: Typed"]
dependencies = ["rich"]

[project.urls]
Homepage = "https://example.com/a,b"

[project.optional-dependencies]
Web_App = ["fastapi>=0.100", "tomli; python_version < '3.11' or os_name == 'nt'"]
local = ["thing @ https://example.com/a;b.whl", "other @ https://example.com/c.whl ; os_name == 'nt'"]

[project.scripts]
hello = "myproj.cli:main"

[project.gui-scripts]
window = "myproj.cli:main"

[project.entry-points."my.plugins"]
one = "myproj.cli"

[tool.typethon]
modules = ["src/myproj/fast.py"]
"""
LICENSED = {"LICENSE": "MIT\n", "LICENSE.APACHE": "Apache\n", "vendored/a/COPYING": "BSD\n"}


def test_a_wheel_and_an_sdist_hold_everything_the_project_says_about_itself(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    entered(tmp_path, monkeypatch, {**FILES, **LICENSED, "pyproject.toml": PUBLISHED})
    info = unpacked(tmp_path) / "my_proj-0.1.0.dist-info"
    raw, unknown = parse_email((info / "METADATA").read_bytes())
    assert unknown == {}
    given = Metadata.from_raw(raw)
    assert given.license_expression == "MIT OR Apache-2.0"
    assert given.license_files == ["LICENSE", "LICENSE.APACHE", "vendored/a/COPYING"]
    assert (given.author, given.author_email) == ("B, C", '"Kim, A" <a@example.com>')
    assert (given.maintainer, given.maintainer_email) == (None, "m@example.com")
    assert given.keywords == ["fast", "typed"]
    assert given.classifiers == ["Programming Language :: Python :: 3", "Typing :: Typed"]
    assert given.project_urls == {"Homepage": "https://example.com/a,b"}
    assert given.provides_extra == ["web-app", "local"]
    assert given.description_content_type == "text/plain"
    assert [str(r) for r in given.requires_dist or []] == [
        "rich",
        'fastapi>=0.100; extra == "web-app"',
        'tomli; (python_version < "3.11" or os_name == "nt") and extra == "web-app"',
        'thing @ https://example.com/a;b.whl ; extra == "local"',
        'other @ https://example.com/c.whl ; os_name == "nt" and extra == "local"',
    ]
    assert (info / "entry_points.txt").read_text() == (
        "[my.plugins]\none = myproj.cli\n\n[console_scripts]\nhello = myproj.cli:main\n\n"
        "[gui_scripts]\nwindow = myproj.cli:main\n"
    )
    assert {name: (info / "licenses" / name).read_text() for name in LICENSED} == LICENSED
    name = backend.build_sdist(str(tmp_path / "dist"))
    with tarfile.open(tmp_path / "dist" / name) as sdist:
        assert {f"my_proj-0.1.0/{path}" for path in LICENSED} <= set(sdist.getnames())
        packed = sdist.extractfile("my_proj-0.1.0/PKG-INFO")
        assert packed is not None
        assert packed.read() == (info / "METADATA").read_bytes()


@pytest.mark.parametrize("given", ['license = {text = "A\\nB"}', 'license = {file = "LICENSE"}'])
def test_a_license_written_as_a_table_is_the_text_of_the_license(
    given: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = PYPROJECT.replace('description = "A demo"', given)
    entered(tmp_path, monkeypatch, {**FILES, "LICENSE": "A\nB\n", "pyproject.toml": text})
    about = backend.project(Path.cwd()).metadata
    assert "\nLicense: A\n        B\nLicense-File: LICENSE\n" in about.text
    assert about.licenses == [Path.cwd() / "LICENSE"]


SHARED = {
    "src/alone.py": "import shared.sums\n\n\ndef three() -> int:\n    return shared.sums.plus(1, 2)\n",
    "src/shared/__init__.py": "",
    "src/shared/sums.py": "def plus(a: int, b: int) -> int:\n    return a + b\n",
    "src/shared/notes.txt": "",
}


def test_an_sdist_holds_the_files_of_other_packages_that_a_module_is_built_from(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = PYPROJECT.replace("src/myproj/fast.py", "src/alone.py").replace("myproj.cli:main", "alone:three")
    entered(tmp_path, monkeypatch, {"pyproject.toml": text, "README.md": "", **SHARED})
    name = backend.build_sdist(str(tmp_path / "dist"))
    with tarfile.open(tmp_path / "dist" / name) as sdist:
        sdist.extractall(tmp_path / "again", filter="data")
    monkeypatch.chdir(tmp_path / "again" / "my_proj-0.1.0")
    caller = "import alone\n\nprint(alone.three())\n"
    assert run_importing(caller, unpacked(tmp_path)).stdout == "3\n"


def test_build_sdist_holds_the_sources_and_pkg_info(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    entered(tmp_path, monkeypatch, FILES)
    name = backend.build_sdist(str(tmp_path / "dist"))
    assert name == "my_proj-0.1.0.tar.gz"
    with tarfile.open(tmp_path / "dist" / name) as sdist:
        assert sorted(sdist.getnames()) == [
            "my_proj-0.1.0/PKG-INFO",
            "my_proj-0.1.0/README.md",
            "my_proj-0.1.0/pyproject.toml",
            "my_proj-0.1.0/src/myproj/__init__.py",
            "my_proj-0.1.0/src/myproj/cli.py",
            "my_proj-0.1.0/src/myproj/data.txt",
            "my_proj-0.1.0/src/myproj/fast.json",
            "my_proj-0.1.0/src/myproj/fast.py",
        ]
        info = sdist.extractfile("my_proj-0.1.0/PKG-INFO")
        assert info is not None
        assert info.read().decode() == METADATA


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ('version = "0.1.0"', 'dynamic = ["version"]', "`dynamic` in `[project]`"),
        ('description = "A demo"', 'import-names = ["a"]', "`import-names` in `[project]`"),
        ('version = "0.1.0"', "", "`version` in `[project]` is missing"),
        ('"A demo"', '''"A\\nLicense: x"''', "`description` in `[project]` is a text of one line"),
        ('readme = "README.md"', 'readme = "NONE.md"', "`readme` in `[project]` names `NONE.md`"),
        ('"A demo"', '"A"\nauthors = ["A"]', "`authors` in `[project]` is a list of tables"),
        ('"A demo"', '"A"\nlicense = {name = "MIT"}', "`license` in `[project]` is an SPDX expression"),
        ('"A demo"', '"A"\nlicense-files = ["../x"]', "has `../x`, which leads out of the project"),
        ('"A demo"', '"A"\nlicense-files = ["x*"]', "has `x*`, which no file of the project matches"),
        (
            '"A demo"',
            '"A"\nlicense = "MIT"\nclassifiers = ["License :: OSI Approved :: MIT License"]',
            "leave the `License ::` lines out of `classifiers`",
        ),
        (
            "[build-system]",
            '[project.entry-points.console_scripts]\na = "b:c"\n\n[build-system]',
            "`[project.scripts]`",
        ),
        ('modules = ["src/myproj/fast.py"]', 'modules = ["src/myproj/slow.py"]', "src/myproj/slow.py"),
    ],
)
def test_a_project_typethon_cannot_read_is_rejected_with_its_reason(
    old: str, new: str, message: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    entered(tmp_path, monkeypatch, {**FILES, "pyproject.toml": PYPROJECT.replace(old, new)})
    with pytest.raises(ValueError, match=re.escape(message)):
        backend.build_wheel(str(tmp_path / "dist"))


def test_a_module_typethon_rejects_prints_each_error_with_its_file_and_source_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    entered(tmp_path, monkeypatch, {**FILES, "src/myproj/fast.py": FAST.replace("t = 0", 't = ""')})
    with pytest.raises(CompileError):
        backend.build_wheel(str(tmp_path / "dist"))
    assert capsys.readouterr().err == (
        "error[unsupported-operator]: unsupported operand types str and int\n"
        "  --> src/myproj/fast.py:13:9\n"
        "   |\n"
        "13 |         t += item.count\n"
        "   |         ^^^^^^^^^^^^^^^\n"
        "   = help: `+` joins two texts; write the number as one: `str(item.count)`\n"
        "\n"
        "1 error\n"
    )


def test_build_editable_compiles_beside_the_source_and_points_python_at_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = entered(tmp_path, monkeypatch, FILES)
    name = backend.build_editable(str(tmp_path / "dist"))
    assert name == f"my_proj-0.1.0-{TAG}.whl"
    with zipfile.ZipFile(tmp_path / "dist" / name) as wheel:
        assert sorted(wheel.namelist()) == [
            "__editable__.my_proj-0.1.0.pth",
            "my_proj-0.1.0.dist-info/METADATA",
            "my_proj-0.1.0.dist-info/RECORD",
            "my_proj-0.1.0.dist-info/WHEEL",
            "my_proj-0.1.0.dist-info/entry_points.txt",
            "my_proj-0.1.0.dist-info/typethon.json",
        ]
        assert wheel.read("__editable__.my_proj-0.1.0.pth").decode() == f"{project / 'src'}\n"
    package = project / "src" / "myproj"
    assert sorted(p.name for p in package.glob("fast*")) == sorted(
        ["fast.json", "fast.py", "fast.pyi", f"fast{SUFFIX}"]
    )
    got = run_importing(CALLER + "print(fast.__file__.endswith('" + SUFFIX + "'))\n", project / "src")
    assert (got.stdout, got.stderr) == ("3 Item(name='c', count=1)\nTrue\n", "")
    wheel_name = backend.build_wheel(str(tmp_path / "again"))
    with zipfile.ZipFile(tmp_path / "again" / wheel_name) as wheel:
        assert sorted(n for n in wheel.namelist() if n.startswith("myproj/fast")) == sorted(
            [f"myproj/fast{SUFFIX}", "myproj/fast.json", "myproj/fast.py", "myproj/fast.pyi"]
        )


def test_a_module_builds_with_the_compiler_cc_names_and_warnings_left_as_warnings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    called = tmp_path / "called"
    compiler = tmp_path / "my-cc"
    compiler.write_text(f'#!/bin/sh\necho "$@" > {called}\nexec cc "$@"\n')
    compiler.chmod(0o755)
    monkeypatch.setenv("CC", f"{compiler} -pthread")
    monkeypatch.delenv("CFLAGS", raising=False)
    entered(tmp_path, monkeypatch, FILES)
    backend.build_wheel(str(tmp_path / "dist"))
    flags = called.read_text().split()
    assert "-pthread" in flags
    assert "-Werror" not in flags
