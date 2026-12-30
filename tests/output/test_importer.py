import subprocess
import sys
from pathlib import Path

import pytest
from support.native import TIMEOUT, clean_output, run_script, write_files

from typethon import manifest

FILES = {
    "pyproject.toml": '[tool.typethon]\nmodules = ["src/myproj/fast.py", "src/myproj/missing.py"]\n',
    "src/myproj/__init__.py": "",
    "src/myproj/fast.py": "from .scale import scaled\n\n\ndef total(n: list[int]) -> int:\n    return scaled(sum(n))\n",
    "src/myproj/scale.py": "def scaled(n: int) -> int:\n    return n * 2\n",
    "src/myproj/plain.py": "def total(xs):\n    return sum(xs)\n",
}
INSTALL = "import sys\n\nimport typethon.importer\n\nsys.path.insert(0, sys.argv[1])\ntypethon.importer.install()\n"
CALLER = f"""{INSTALL}
from myproj import fast, plain, scale

print(fast.total([1, 2]), fast.__name__, sys.modules["myproj.fast"] is fast)
print([m.__file__.endswith(".py") for m in (fast, plain, scale)], "typethon.driver" in sys.modules)
"""
REJECTED = f"""{INSTALL}
try:
    import myproj.fast
except ImportError as e:
    print(e.name, e.path.endswith("fast.py"), e)
typethon.importer.uninstall()
import myproj.fast

print(myproj.fast.__file__.endswith(".py"), typethon.importer.FINDER in sys.meta_path)
"""


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    wrapper = tmp_path / "counted-cc"
    linked = f'echo linked >> "{tmp_path / "builds"}"'
    wrapper.write_text(f'#!/bin/sh\ncase " $* " in *" -c "*|*" --version "*) ;; *) {linked} ;; esac\nexec cc "$@"\n')
    wrapper.chmod(0o755)
    monkeypatch.setenv("CC", str(wrapper))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    write_files(tmp_path / "proj", FILES)
    return tmp_path / "proj"


def builds(project: Path) -> int:
    log = project.parent / "builds"
    return log.read_text().count("linked") if log.exists() else 0


def cached(project: Path) -> list[str]:
    folder = project.parent / "cache" / "typethon" / "modules"
    return [p.relative_to(folder).as_posix().partition("/")[2] for p in folder.rglob("*") if p.is_file()]


def imported(project: Path) -> tuple[list[str], int]:
    out = clean_output(run_script(CALLER, str(project / "src")))
    return out.splitlines(), builds(project)


def test_a_listed_module_is_built_when_imported_and_again_only_after_a_file_of_it_changes(project: Path) -> None:
    native = "[False, True, True]"
    assert imported(project) == (["6 myproj.fast True", f"{native} True"], 1)
    assert imported(project) == (["6 myproj.fast True", f"{native} False"], 1)
    (project / "src/myproj/scale.py").write_text(FILES["src/myproj/scale.py"].replace("* 2", "* 5"))
    assert imported(project) == (["15 myproj.fast True", f"{native} True"], 2)
    (project / "src/myproj/plain.py").write_text(FILES["src/myproj/plain.py"] + "\n")
    write_files(project, {"src/myproj/scale.py": FILES["src/myproj/scale.py"]})
    assert imported(project) == (["6 myproj.fast True", f"{native} False"], 2)


def test_processes_that_import_a_module_at_once_each_get_it_whole(project: Path) -> None:
    command = [sys.executable, "-c", CALLER, str(project / "src")]
    running = [subprocess.Popen(command, stdout=subprocess.PIPE, text=True) for _ in range(2)]
    outs = [process.communicate(timeout=TIMEOUT)[0].splitlines()[0] for process in running]
    assert outs == ["6 myproj.fast True"] * 2
    assert cached(project) == [f"myproj/fast{manifest.EXTENSION}"]


def test_a_module_typethon_rejects_raises_import_error_with_its_diagnostics(project: Path) -> None:
    write_files(project, {"src/myproj/fast.py": 'def total(xs: list[int]) -> int:\n    return sum(xs) + "a"\n'})
    out = clean_output(run_script(REJECTED, str(project / "src")))
    assert out == (
        "myproj.fast True typethon cannot compile `src/myproj/fast.py`:\n"
        "error[unsupported-operator]: unsupported operand types int and str\n"
        " --> src/myproj/fast.py:2:12\n"
        "  |\n"
        '2 |     return sum(xs) + "a"\n'
        "  |            ^^^^^^^^^^^^^\n"
        "  = help: `+` joins two texts; write the number as one: `str(sum(xs))`\n"
        "\n"
        "1 error\n"
        "\n"
        "True False\n"
    )
    assert (builds(project), cached(project)) == (0, [])


def test_a_module_is_built_again_once_a_package_it_tries_to_import_is_installed(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fast = "try:\n    import quick_sums\nexcept ImportError:\n    pass\n\n\ndef one() -> int:\n    return 1\n"
    (project / "src/myproj/fast.py").write_text(fast)
    m = manifest.modules_near(project / "src" / "myproj")[(project / "src/myproj/fast.py").resolve()]
    before = manifest.build_key([m])
    write_files(project.parent / "site", {"quick_sums.py": ""})
    monkeypatch.syspath_prepend(project.parent / "site")
    assert manifest.build_key([m]) != before


def test_the_files_of_a_module_are_its_packages_and_those_its_imports_reach(tmp_path: Path) -> None:
    files = {
        "app/__init__.py": "import setup\n",
        "app/main.py": "import os\n\nfrom . import models\nfrom .data.rows import *\n",
        "app/models.py": "def read() -> int:\n    import app.late\n\n    return 1\n",
        "app/late.py": "import app.main\n",
        "app/data/rows.py": "from ... import outside\nfrom ..broken import x\n",
        "app/broken.py": "def (\n",
        "app/unused.py": "",
        "other.py": "",
        "setup.py": "",
    }
    write_files(tmp_path, files)
    packages = ["app/__init__.py", "setup.py"]
    reached = ["app/broken.py", "app/data/rows.py", "app/late.py", "app/main.py", "app/models.py"]
    for name, others in {"app/main.py": reached, "app/unused.py": ["app/unused.py"]}.items():
        read = manifest.files_read(manifest.found(tmp_path, name))
        assert {p.relative_to(tmp_path).as_posix() for p in read} == {*packages, *others}


def test_modules_that_read_one_another_are_built_once_and_share_what_they_hold(project: Path) -> None:
    held = (
        "class Late(ValueError):\n    pass\n\n\nn = 0\n\n\ndef up() -> int:\n    global n\n    n += 1\n    return n\n"
    )
    fast = "from .scale import Late, up\n\n\ndef late() -> None:\n    raise Late(str(up()))\n"
    listed = '[tool.typethon]\nmodules = ["src/myproj/fast.py", "src/myproj/scale.py"]\n'
    write_files(project, {"pyproject.toml": listed, "src/myproj/fast.py": fast, "src/myproj/scale.py": held})
    caller = f"""{INSTALL}
from myproj import fast, scale

try:
    fast.late()
except scale.Late as e:
    print(e, scale.up(), scale.Late.__module__, fast.__name__, "typethon.driver" in sys.modules)
print([m.__file__.endswith(".py") for m in (fast, scale)], fast.up is scale.up)
"""
    for building in (True, False):
        out = clean_output(run_script(caller, str(project / "src")))
        assert out == f"1 2 myproj.scale myproj.fast {building}\n[False, False] True\n"
    assert builds(project) == 3
    names = ("myproj/fast", "myproj/scale", "myproj_fast__typethon")
    assert sorted(cached(project)) == [f"{name}{manifest.EXTENSION}" for name in names]
