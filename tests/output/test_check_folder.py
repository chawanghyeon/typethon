import json
from pathlib import Path

import pytest
from support.native import write_files

from typethon.cli import main

GUARD = '\n\nif __name__ == "__main__":\n    main()\n'
LISTED = (
    '[project]\nname = "p"\nversion = "1"\n\n[tool.typethon]\nmodules = ["src/p/a.py", "src/p/b.py", "src/p/c.py"]\n'
)
LOOSE = {
    "one.py": "import util\n\n\ndef main() -> None:\n    print(util.used())\n" + GUARD,
    "two.py": 'import util\n\n\ndef main() -> None:\n    print(util.used(), 2 + "b")\n' + GUARD,
    "util.py": "def used() -> int:\n    return math.floor(1.5)\n",
    "web.py": 'from fastapi import FastAPI\n\napp = FastAPI()\n\n\n@app.get("/")\ndef home() -> int:\n    return "a"\n',
    "pkg/__init__.py": "",
    "pkg/outer.py": 'from pkg.inner import f\n\n\ndef g(xs: list[list[int]]) -> int:\n    return f(xs) + "x"\n',
    "pkg/inner.py": "def f(xs: list[list[int]]) -> list[int]:\n    return xs[0]\n",
    ".venv/bad.py": "x = (\n",
    "env/pyvenv.cfg": "",
    "env/bad.py": "x = (\n",
}
MODULES = {
    "pyproject.toml": LISTED,
    "src/p/__init__.py": "",
    "src/p/a.py": "def a() -> int:\n    return 1\n",
    "src/p/b.py": "from p.a import a\n\n\ndef b() -> str:\n    return a()\n",
    "src/p/c.py": 'def c() -> int:\n    return ""\n',
    "tests/test_a.py": "import pytest\n",
}


def places(capsys: pytest.CaptureFixture[str], *options: str) -> list[tuple[str, int, str]]:
    assert main(["check", "--format", "json", *options]) == 1
    return [(d["file"], d["start"]["line"], d["code"]) for d in json.loads(capsys.readouterr().out)]


def test_a_folder_is_checked_with_each_error_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    write_files(tmp_path / "app", LOOSE)
    monkeypatch.chdir(tmp_path)
    assert places(capsys, "app") == [
        ("app/util.py", 2, "missing-import"),
        ("app/two.py", 5, "unsupported-operator"),
        ("app/web.py", 8, "invalid-return-type"),
        ("app/pkg/outer.py", 5, "unsupported-operator"),
        ("app/pkg/inner.py", 1, "move-out-of-borrow"),
    ]


def test_a_folder_is_fixed_as_a_whole(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    write_files(tmp_path / "app", LOOSE)
    monkeypatch.chdir(tmp_path)
    assert main(["check", "--fix", "app"]) == 1
    err = capsys.readouterr().err
    assert err.startswith("fixed 2 errors in app/util.py, app/pkg/inner.py\nerror[")
    assert err.endswith("\n3 errors\n")
    assert "-> borrow[list[int]]:" in (tmp_path / "app" / "pkg" / "inner.py").read_text()


@pytest.mark.parametrize("folder", [".", "src", "src/p"])
def test_a_project_is_checked_by_the_modules_it_lists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], folder: str
) -> None:
    write_files(tmp_path, MODULES)
    monkeypatch.chdir(tmp_path)
    want = [("src/p/b.py", 5, "invalid-return-type"), ("src/p/c.py", 2, "invalid-return-type")]
    assert places(capsys, folder) == want


def test_a_project_inside_a_folder_is_checked_by_the_modules_it_lists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    write_files(tmp_path, {"main.py": LOOSE["two.py"], "util.py": LOOSE["util.py"]})
    write_files(tmp_path / "inner", MODULES)
    monkeypatch.chdir(tmp_path)
    files = [file for file, _, _ in places(capsys, ".")]
    assert files == ["inner/src/p/b.py", "inner/src/p/c.py", "main.py", "util.py"]


def test_a_folder_without_an_error_prints_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_files(tmp_path, {"a.py": MODULES["src/p/a.py"], "my-tool.py": "def main() -> None:\n    print(1)\n" + GUARD})
    assert main(["check", str(tmp_path)]) == 0
    assert main(["check", "--module", str(tmp_path / "a.py")]) == 0
    assert capsys.readouterr() == ("", "")
    assert main(["check", "--format", "json", str(tmp_path)]) == 0
    assert capsys.readouterr() == ("[]\n", "")


@pytest.mark.parametrize("command", ["check", "run"])
def test_a_file_that_is_not_utf_8_is_an_error_of_its_own(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], command: str
) -> None:
    path = tmp_path / "bad.py"
    path.write_bytes(b'x = "\xcf\xfa"\n')
    (tmp_path / "worse.py").write_text(MODULES["src/p/c.py"])
    assert main([command, str(path)]) == 1
    told = "the file is not UTF-8: it has the byte 0xcf at position 5"
    assert capsys.readouterr().err.startswith(f"error[invalid-syntax]: {told}\n --> {path}:1:1\n")
    assert main(["check", "--fix", str(tmp_path)]) == 1
    err = capsys.readouterr().err
    assert told in err
    assert err.endswith("\n2 errors\n")


@pytest.mark.parametrize(
    ("folder", "message"),
    [
        ("empty", "there is no `.py` file in 'empty' to check"),
        ("tests", "there is no module of `[tool.typethon] modules` in 'tests' to check"),
    ],
)
def test_a_folder_that_holds_nothing_to_check_is_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], folder: str, message: str
) -> None:
    write_files(tmp_path, MODULES if folder == "tests" else {"empty/notes.txt": ""})
    monkeypatch.chdir(tmp_path)
    assert main(["check", folder]) == 1
    assert capsys.readouterr().err == f"typethon: {message}\n"
