import sysconfig
from collections.abc import Callable
from pathlib import Path

import pytest
from support.native import run_importing
from support.sanitized_module import sanitized_flags, with_sanitizer
from support.wheels import entered, unpacked

from typethon import backend, driver
from typethon.diagnostics.errors import CompileError

ERRORS = """class ParseError(ValueError):
    pass


class FieldError(ParseError):
    def __init__(self, field: str, line: int) -> None:
        super().__init__(f"{field} at {line}")
        self.field: str = field
        self.line: int = line
"""
STATE = """from dataclasses import dataclass
from typing import NamedTuple

print("state loads")
count = 0
names: list[str] = ["first"]


@dataclass
class Item:
    name: str
    size: int = 1


class Point(NamedTuple):
    x: int
    y: int = 2


def bump(name: str) -> None:
    global count, names
    count += 1
    names.append(name)


def total() -> int:
    return count
"""
WRITER = """from .errors import FieldError, ParseError
from .state import Item, Point, bump, total

print("writer loads", total())
bump("writer")
LIMITS = {"a": 1}


def hit(name: str) -> int:
    bump(name)
    return total()


def parse(text: str) -> Item:
    if not text:
        raise ParseError("empty")
    if text == "?":
        raise FieldError(text, 3)
    return Item(text, len(text))


def corner() -> Point:
    return Point(LIMITS["a"])
"""
READER = """from pkg import state
from pkg.state import Item, Point

print("reader loads", state.total(), state.names)
SEEN = list(state.names)


class Item2(ValueError):
    pass


def seen() -> tuple[int, list[str], list[str]]:
    return state.total(), list(state.names), list(SEEN)


def size(item: Item) -> int:
    return item.size


def moved(p: Point) -> Point:
    return Point(p.x + 1, p.y)
"""
PROJECT = """[project]
name = "proj"
version = "1"

[tool.typethon]
modules = [LISTED]
"""
FILES = {
    "src/pkg/__init__.py": "",
    "src/pkg/errors.py": ERRORS,
    "src/pkg/state.py": STATE,
    "src/pkg/writer.py": WRITER,
    "src/pkg/reader.py": READER,
}
CALLER = """import copy
import pickle
import sys

from pkg import writer
print(sorted(name for name in sys.modules if name.startswith("pkg.")))
from pkg import errors, reader, state

print(writer.hit("x"), reader.seen(), state.total())
for text in ("", "?"):
    try:
        writer.parse(text)
    except errors.ParseError as e:
        print(type(e) is errors.ParseError, type(e) is errors.FieldError, type(e).__module__, e.args, vars(e))
item = writer.parse("four")
print(item, reader.size(item), isinstance(item, state.Item), writer.Item is state.Item is reader.Item)
print(type(item).__module__, pickle.loads(pickle.dumps(item)) == item, copy.copy(item))
print(reader.moved(writer.corner()), type(writer.corner()) is state.Point, writer.Point is state.Point)
print(writer.bump is state.bump, writer.bump.__module__, writer.hit.__module__, writer.__name__)
print(reader.Item2.__module__, issubclass(errors.FieldError, errors.ParseError))
"""


def project(files: dict[str, str], listed: list[str]) -> dict[str, str]:
    names = ", ".join(f'"src/{name}"' for name in listed)
    return {"pyproject.toml": PROJECT.replace("LISTED", names), **files}


def both(tmp_path: Path, caller: str) -> tuple[str, str]:
    site = unpacked(tmp_path)
    got, want = run_importing(caller, site), run_importing(caller, tmp_path / "proj" / "src")
    assert (want.returncode, want.stderr) == (0, "")
    assert (got.returncode, got.stderr) == (0, "")
    return got.stdout, want.stdout


EVERY = ["pkg/errors.py", "pkg/state.py", "pkg/writer.py", "pkg/reader.py"]


def test_listed_modules_share_the_classes_and_values_of_a_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    entered(tmp_path, monkeypatch, project(FILES, EVERY))
    got, want = both(tmp_path, CALLER)
    assert got == want


ORDER = {
    "src/pkg/__init__.py": 'print("package")\n',
    "src/pkg/first.py": """import pkg.second

print("first", pkg.second.NAMES)
pkg.second.NAMES.append("first")


def names() -> list[str]:
    return list(pkg.second.NAMES)
""",
    "src/pkg/second.py": """import os

import pkg.first

print("second", os.environ["STEP"])
NAMES = ["second"]
SIZE = {"1": 1}[os.environ["STEP"]]
print("second ends", SIZE)


def names() -> list[str]:
    return pkg.first.names()
""",
}
LATER = {
    "src/pkg/first.py": """import pkg.second

print("first")


def names() -> list[str]:
    return list(pkg.second.NAMES)
"""
}
STEPS = """import os
import sys

for step in ("0", "1"):
    os.environ["STEP"] = step
    try:
        import pkg.STARTS
    except KeyError as e:
        print("failed", e, "pkg.STARTS" in sys.modules)
import pkg.first, pkg.second
print(pkg.first.names() == pkg.second.names(), sorted(name for name in sys.modules if name.startswith("pkg.")))
"""


@pytest.mark.parametrize("starts", ["first", "second"])
def test_files_of_an_import_cycle_run_in_the_order_of_cpython(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, starts: str
) -> None:
    files = {**ORDER, **LATER}
    entered(tmp_path, monkeypatch, project(files, ["pkg/first.py", "pkg/second.py"]))
    got, want = both(tmp_path, STEPS.replace("STARTS", starts))
    assert got == want


def test_a_file_the_import_cycle_reaches_too_early_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    entered(tmp_path, monkeypatch, project(ORDER, ["pkg/first.py", "pkg/second.py"]))
    with pytest.raises(CompileError):
        backend.build_wheel(str(tmp_path / "dist"))
    assert "`NAMES`" in capsys.readouterr().err


@pytest.mark.parametrize("caller", [CALLER, STEPS.replace("STARTS", "second")], ids=["shared", "failed"])
def test_a_bundle_is_memory_clean(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caller: str) -> None:
    flags = sanitized_flags()
    monkeypatch.setattr(driver, "extension_flags", lambda: flags)
    files = {**FILES, **ORDER, **LATER}
    entered(tmp_path, monkeypatch, project(files, [*EVERY, "pkg/first.py", "pkg/second.py"]))
    done = with_sanitizer(caller, unpacked(tmp_path))
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.endswith("True\n" if caller == CALLER else "]\n")


READER_STUB = """from pkg.state import Item as Item
from pkg.state import Point as Point


__all__ = ["Item", "Point", "Item2", "seen", "size", "moved"]


class Item2(ValueError): ...


def seen() -> tuple[int, list[str], list[str]]: ...
def size(item: Item) -> int: ...
def moved(p: Point) -> Point: ...
"""


def test_a_stub_imports_what_another_file_defines(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    entered(tmp_path, monkeypatch, project(FILES, EVERY))
    site = unpacked(tmp_path)
    assert (site / "pkg" / "reader.pyi").read_text() == READER_STUB
    suffix = sysconfig.get_config_var("EXT_SUFFIX")
    assert (site / f"pkg_errors__typethon{suffix}").is_file()
    assert (site / "pkg" / "state.py").read_text() == FILES["src/pkg/state.py"]


COPIED = {
    "src/pkg/__init__.py": """import sys

VERSION = "1.0"


class PackageError(ValueError):
    pass


sys.stdout.write("package loads\\n")
""",
    "src/pkg/pure.py": "NAMES = [1, 2]\n\n\ndef twice(n: int) -> int:\n    return n * NAMES[1]\n",
    "src/pkg/errors.py": "class Late(ValueError):\n    pass\n",
    "src/pkg/state.py": "n = 0\n\n\ndef up() -> int:\n    global n\n    n += 1\n    return n\n",
    "src/pkg/kinds.py": "from typing import NamedTuple\n\n\nclass Kind(NamedTuple):\n    n: int\n",
    "src/pkg/loud.py": 'print("loud")\n\n\ndef three() -> int:\n    return 3\n',
    "src/pkg/clock.py": "import time\n\nSTART = time.time()\n",
}


@pytest.fixture
def told(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> Callable[[str], str]:
    def refused(fast: str) -> str:
        entered(tmp_path, monkeypatch, project({**COPIED, "src/pkg/fast.py": fast}, ["pkg/fast.py"]))
        with pytest.raises(CompileError):
            backend.build_wheel(str(tmp_path / "dist"))
        return capsys.readouterr().err

    return refused


TOLD = """error[invalid-import]: WHAT
 --> src/pkg/FILE.py:LINE
  |
SHOWN
  = help: `src/pkg/FILE.py` is read by a listed module: list it in `[tool.typethon] modules` too, so both share it

1 error
"""
CLASS = "this class would be two classes: Python has one from this file, and the compiled module another"
VALUE = "this value would be two values: Python has one from this file, and the compiled module changes another"
TWICE = "this line would run twice: once as Python loads this file, and once in the compiled module"


@pytest.mark.parametrize(
    ("taken", "body", "what", "line"),
    [
        ("errors import Late", 'raise Late("x")', CLASS, "1:1"),
        ("state import up", "print(up())", VALUE, "1:1"),
        ("kinds import Kind", "print(Kind(1))", CLASS, "4:1"),
        ("loud import three", "print(three())", TWICE, "1:1"),
        ("clock import START", "print(START)", TWICE, "3:1"),
    ],
    ids=["exception", "value", "record", "output", "clock"],
)
def test_a_file_of_which_python_would_have_another_copy_is_to_be_listed(
    told: Callable[[str], str], taken: str, body: str, what: str, line: str
) -> None:
    file, number = taken.partition(" ")[0], int(line.partition(":")[0])
    text = COPIED[f"src/pkg/{file}.py"].splitlines()[number - 1]
    shown = f"{number} | {text}\n  | {'^' * len(text)}"
    wanted = TOLD.replace("WHAT", what).replace("LINE", line).replace("SHOWN", shown).replace("FILE", file)
    assert told(f"from pkg.{taken}\n\n\ndef run() -> None:\n    {body}\n") == wanted


HELD = {
    "changed by the top level of another file": (
        "NAMES: list[str] = []",
        "from pkg.held import NAMES\n\nNAMES.append('a')\n\n\ndef run() -> int:\n    return len(NAMES)\n",
        VALUE,
    ),
    "class attribute": (
        "class Made:\n    count: int = 0\n\n\ndef add() -> int:\n    Made.count += 1\n    return Made.count",
        "from pkg.held import add\n\n\ndef run() -> int:\n    return add()\n",
        VALUE,
    ),
    "generic function": (
        "from typing import TypeVar\n\nfrom typethon import own\n\nT = TypeVar('T')\nSEEN: list[str] = []\n\n\n"
        "def note(x: own[T]) -> T:\n    global SEEN\n    SEEN.append('x')\n    return x\n\n\n"
        "def seen() -> int:\n    return len(SEEN)",
        "from pkg.held import seen\n\n\ndef run() -> int:\n    return seen()\n",
        VALUE,
    ),
    "call in a target": (
        "def key(n: int) -> int:\n    print(n)\n    return n\n\n\nTABLE = {1: 1}\nTABLE[key(1)] = 2",
        "from pkg.held import TABLE\n\n\ndef run() -> int:\n    return TABLE[1]\n",
        TWICE,
    ),
    "function of another file": (
        "from pkg.loud import three\n\nTHREE = three()",
        "from pkg.held import THREE\n\n\ndef run() -> int:\n    return THREE\n",
        None,
    ),
}


@pytest.mark.parametrize("given", HELD.values(), ids=HELD.keys())
def test_a_file_that_would_have_two_states_is_to_be_listed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    given: tuple[str, str, str | None],
) -> None:
    held, fast, what = given
    quiet = "def three() -> int:\n    return 3\n"
    files = {**COPIED, "src/pkg/loud.py": quiet, "src/pkg/held.py": f"{held}\n", "src/pkg/fast.py": fast}
    entered(tmp_path, monkeypatch, project(files, ["pkg/fast.py"]))
    if what is None:
        backend.build_wheel(str(tmp_path / "dist"))
        return
    with pytest.raises(CompileError):
        backend.build_wheel(str(tmp_path / "dist"))
    assert capsys.readouterr().err.startswith(f"error[invalid-import]: {what}\n --> src/pkg/held.py:")


def test_a_name_taken_from_the_package_joins_it(told: Callable[[str], str]) -> None:
    err = told("import pkg\n\n\ndef get() -> str:\n    return pkg.VERSION\n")
    assert TWICE in err
    assert "help: move this into a file of its own, and list it in `[tool.typethon] modules`" in err


def test_a_package_file_cannot_be_listed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    entered(tmp_path, monkeypatch, project(FILES, ["pkg/__init__.py"]))
    with pytest.raises(ValueError, match="is left to Python: list the files it imports"):
        backend.build_wheel(str(tmp_path / "dist"))
