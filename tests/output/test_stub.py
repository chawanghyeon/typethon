import platform
import subprocess
import sys
import sysconfig
from pathlib import Path

import pytest
from support.native import build_extension, build_waiting, macos_minimum, run_importing

from typethon import driver

MODULE = """from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple, Self

from typethon import inout, own


@dataclass
class Item:
    name: str
    count: int = 1

    def bump(self: inout[Self], by: int = 1) -> None:
        self.count += by

    def label(self) -> str:
        return self.name + "!"

    def _hidden(self) -> int:
        return 1

    @property
    def size(self) -> int:
        return self.count * 2

    @staticmethod
    def blank() -> Item:
        return Item("", 0)


@dataclass
class Empty:
    pass


@dataclass
class _Inner:
    x: float


def total(items: list[Item], start: int = 0) -> int:
    t = start
    for item in items:
        t += item.count
    return t


def taken(xs: own[list[str]], at: tuple[int, str] | None = None) -> dict[str, int]:
    d: dict[str, int] = {}
    for x in xs:
        d[x + ""] = len(x)
    return d


def inner(x: float) -> _Inner:
    return _Inner(x)


def tags(words: set[str]) -> set[int]:
    return {len(w) for w in words}


def joined(first: str, *rest: str, sep: str = ", ") -> str:
    return sep.join(rest) if rest else first


def keyed(name: str, *, upper: bool = False) -> tuple[str, ...]:
    return (name,)


class Pair(NamedTuple):
    left: int
    right: str = "r"


def paired(p: Pair) -> int:
    return p.left


def _helper() -> None:
    pass
"""

STUB = """from dataclasses import dataclass
from typing import NamedTuple


class Pair(NamedTuple):
    left: int
    right: str = ...


@dataclass
class Item:
    name: str
    count: int = ...

    def bump(self, by: int = ...) -> None: ...
    def label(self) -> str: ...
    @property
    def size(self) -> int: ...
    @staticmethod
    def blank() -> Item: ...


@dataclass
class Empty:
    pass


@dataclass
class _Inner:
    x: float


def total(items: list[Item], start: int = ...) -> int: ...
def taken(xs: list[str], at: tuple[int, str] | None = ...) -> dict[str, int]:
    \"\"\"Takes a copy of `xs`: later changes to one do not show in the other.\"\"\"

def inner(x: float) -> _Inner: ...
def tags(words: set[str]) -> set[int]: ...
def joined(first: str, *rest: str, sep: str = ...) -> str: ...
def keyed(name: str, *, upper: bool = ...) -> tuple[str, ...]: ...
def paired(p: Pair) -> int: ...
"""


def test_a_module_build_writes_a_stub_with_the_types_python_sees(tmp_path: Path) -> None:
    build_extension(MODULE, tmp_path)
    assert (tmp_path / "mod.pyi").read_text() == STUB


def test_a_type_checker_reads_the_stub_and_rejects_a_wrong_argument(tmp_path: Path) -> None:
    build_extension(MODULE, tmp_path)
    (tmp_path / "good.py").write_text("import mod\n\nn: int = mod.total([mod.Item('a')], 2)\nmod.Item('a').bump()\n")
    (tmp_path / "bad.py").write_text("import mod\n\nmod.total(['a'])\n")
    ty = Path(sys.executable).parent / "ty"
    checked = [
        subprocess.run([str(ty), "check", name], cwd=tmp_path, capture_output=True, text=True, check=False)
        for name in ("good.py", "bad.py")
    ]
    assert [c.returncode for c in checked] == [0, 1], checked[0].stdout
    assert "invalid-argument-type" in checked[1].stdout


def test_a_module_built_inside_a_package_carries_its_full_name(tmp_path: Path) -> None:
    package = tmp_path / "pkg"
    package.mkdir()
    (package / "__init__.py").write_text("")
    driver.build_extension(MODULE, package / f"fast{sysconfig.get_config_var('EXT_SUFFIX')}", name="pkg.fast")
    caller = "from pkg import fast\n\nprint(fast.__name__, type(fast.Item('a')).__module__, fast.Item.__module__)\n"
    got = run_importing(caller, tmp_path)
    assert (got.stdout, got.stderr) == ("pkg.fast pkg.fast pkg.fast\n", "")


def test_the_stub_of_a_module_with_all_lists_what_all_lists(tmp_path: Path) -> None:
    build_extension(MODULE + '\n\n__all__ = ["total"]\n', tmp_path)
    stub = (tmp_path / "mod.pyi").read_text()
    assert stub.startswith('from dataclasses import dataclass\n\n\n__all__ = ["total"]\n\n\n@dataclass\nclass Item:\n')
    assert "class Empty" not in stub
    assert stub.endswith("\n\n\ndef total(items: list[Item], start: int = ...) -> int: ...\n")


def macos_version(text: str) -> tuple[int, ...]:
    return tuple(map(int, f"{text}.0.0".split(".")[:3]))


@pytest.mark.skipif(sys.platform != "darwin", reason="the oldest macOS is a Mach-O load command")
def test_the_oldest_macos_is_read_from_a_binary_built_before_macos_10_14(tmp_path: Path) -> None:
    source = tmp_path / "old.c"
    source.write_text("int answer(void) { return 42; }\n")
    out = tmp_path / "old.dylib"
    command = ["cc", "-arch", "x86_64", "-mmacosx-version-min=10.9", "-dynamiclib", str(source), "-o", str(out)]
    subprocess.run(command, check=True, capture_output=True)
    assert macos_minimum(out, "x86_64") == "10.9"


@pytest.mark.skipif(sys.platform != "darwin", reason="the oldest macOS is a Mach-O load command")
def test_a_module_runs_on_the_oldest_macos_its_interpreter_runs_on(tmp_path: Path) -> None:
    out = build_extension(MODULE, tmp_path)
    build_waiting(tmp_path)
    arch = platform.machine()
    oldest = macos_version(macos_minimum(Path(sys.executable).resolve(), arch))
    assert macos_version(macos_minimum(out, arch)) <= max(oldest, driver.MACOS_MINIMUM)


def test_a_module_is_built_for_the_oldest_macos_the_runtime_runs_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sysconfig.get_config_vars(), "MACOSX_DEPLOYMENT_TARGET", "10.9")
    monkeypatch.setattr(platform, "machine", lambda: "x86_64")
    assert driver.macos_target() == (10, 13)


def test_the_stub_declares_each_public_exception_with_its_base(tmp_path: Path) -> None:
    module = "class ParseError(ValueError):\n    pass\n\n\nclass _Quiet(ParseError):\n    pass\n\n\n"
    module += 'def parse(s: str) -> int:\n    if s == "":\n        raise _Quiet("empty")\n    return int(s)\n'
    build_extension(module, tmp_path)
    assert (tmp_path / "mod.pyi").read_text() == (
        "class ParseError(ValueError): ...\n\n\ndef parse(s: str) -> int: ...\n"
    )


OWN_MODULE = """from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Self

from typethon import inout, own


@dataclass
class Item:
    tags: list[str]

    def __iadd__(self: inout[Self], more: own[list[str]]) -> Self:
        self.tags += more
        return self

    def into(self: own[Self]) -> list[str]:
        return self.tags

    def count(self) -> int:
        return len(self.tags)


class Box:
    def __init__(self, items: own[list[Item]], f: own[Callable[[int], int]], n: own[int]) -> None:
        self.items: list[Item] = items
        self.f: Callable[[int], int] = f
        self.n: int = n


def many(a: own[Any], b: own[dict[str, int]], c: own[Item | None], d: own[tuple[int, str]], *e: list[int]) -> int:
    return len(b)


def plain(xs: list[int]) -> int:
    return len(xs)
"""

OWN_STUB = '''from collections.abc import Callable
from typing import Any
from dataclasses import dataclass


@dataclass
class Item:
    tags: list[str]

    def __iadd__(self, more: list[str]) -> Item:
        """Takes a copy of `more`: later changes to one do not show in the other."""

    def into(self) -> list[str]:
        """Takes a copy of `self`: later changes to one do not show in the other."""

    def count(self) -> int: ...


class Box:
    items: list[Item]
    f: Callable[[int], int]
    n: int

    def __init__(self, items: list[Item], f: Callable[[int], int], n: int) -> None:
        """Takes a copy of `items`: later changes to one do not show in the other."""


def many(a: Any, b: dict[str, int], c: Item | None, d: tuple[int, str], *e: list[int]) -> int:
    """Takes a copy of `a`, `b` and `c`: later changes to one do not show in the other."""

def plain(xs: list[int]) -> int: ...
'''


def test_the_stub_says_which_arguments_the_module_takes_a_copy_of(tmp_path: Path) -> None:
    build_extension(OWN_MODULE, tmp_path)
    assert (tmp_path / "mod.pyi").read_text() == OWN_STUB
    caller = "import mod\n\ni = mod.Item(['x'])\nb = mod.Box([i], abs, 1)\ni.tags = ['y']\nprint(b.items, i)\n"
    assert run_importing(caller, tmp_path).stdout == "[Item(tags=['x'])] Item(tags=['y'])\n"


INIT_MODULE = """from dataclasses import dataclass


class Account:
    def __init__(self, owner: str, balance: int = 0) -> None:
        self.owner: str = owner
        self.balance: int = balance
        self.history: list[int] = []

    def total(self) -> int:
        return self.balance + sum(self.history)


@dataclass
class Scaled:
    x: int

    def __init__(self, x: int) -> None:
        self.x = x * 2
"""

INIT_STUB = """from dataclasses import dataclass


class Account:
    owner: str
    balance: int
    history: list[int]

    def __init__(self, owner: str, balance: int = ...) -> None: ...
    def total(self) -> int: ...


@dataclass
class Scaled:
    x: int

    def __init__(self, x: int) -> None: ...
"""


def test_the_stub_of_a_class_with_init_declares_its_fields_and_init(tmp_path: Path) -> None:
    build_extension(INIT_MODULE, tmp_path)
    assert (tmp_path / "mod.pyi").read_text() == INIT_STUB


SUBCLASS_MODULE = """from typing import Self


class Shape:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def describe(self) -> str:
        return self.name

    @classmethod
    def named(cls, name: str) -> Self:
        return cls(name)


class Square(Shape):
    def __init__(self, side: float) -> None:
        super().__init__("square")
        self.side: float = side

    def describe(self) -> str:
        return "a " + super().describe()
"""

SUBCLASS_STUB = """class Shape:
    name: str

    def __init__(self, name: str) -> None: ...
    def describe(self) -> str: ...
    @staticmethod
    def named(name: str) -> Shape: ...


class Square:
    name: str
    side: float

    def __init__(self, side: float) -> None: ...
    def describe(self) -> str: ...
"""


def test_the_stub_of_a_subclass_names_no_base_and_only_inherited_methods_that_compile_for_it(tmp_path: Path) -> None:
    build_extension(SUBCLASS_MODULE, tmp_path)
    assert (tmp_path / "mod.pyi").read_text() == SUBCLASS_STUB


NEVER_RETURNS = """from typing import Never, NoReturn


def stop(message: str) -> NoReturn:
    raise ValueError(message)


def leave() -> Never:
    raise SystemExit(1)
"""

NEVER_RETURNS_STUB = """from typing import NoReturn


def stop(message: str) -> NoReturn: ...
def leave() -> NoReturn: ...
"""


def test_the_stub_says_which_functions_never_return(tmp_path: Path) -> None:
    build_extension(NEVER_RETURNS, tmp_path)
    assert (tmp_path / "mod.pyi").read_text() == NEVER_RETURNS_STUB


SPECIAL_MODULE = """from collections.abc import Iterator
from typing import Self

from typethon import inout


class TextError(ValueError):
    def __init__(self, text: str, at: int = 0) -> None:
        super().__init__(f"{text} at {at}")
        self.at: int = at

    @property
    def shown(self) -> str:
        return str(self.at)


class PlainError(TextError):
    pass


class Text:
    def __init__(self, text: str) -> None:
        self.text: str = text

    def __eq__(self, other: "Text") -> bool:
        return self.text == other.text

    def __getitem__(self, i: int) -> str:
        return self.text[i]

    def __iter__(self) -> Iterator[str]:
        for c in self.text:
            yield c

    def __enter__(self) -> Self:
        return self

    def __exit__(self: inout[Self], kind: object, value: object, trace: object) -> None:
        self.text = ""
"""

SPECIAL_STUB = """from collections.abc import Iterator


class TextError(ValueError):
    at: int

    def __init__(self, text: str, at: int = ...) -> None: ...
    @property
    def shown(self) -> str: ...


class PlainError(TextError):
    at: int

    def __init__(self, text: str, at: int = ...) -> None: ...
    @property
    def shown(self) -> str: ...


class Text:
    text: str

    def __init__(self, text: str) -> None: ...
    def __eq__(self, other: object) -> bool: ...
    def __getitem__(self, i: int) -> str: ...
    def __iter__(self) -> Iterator[str]: ...
    def __enter__(self) -> Text: ...
    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None: ...
"""


def test_the_stub_declares_special_methods_and_the_fields_of_an_exception(tmp_path: Path) -> None:
    build_extension(SPECIAL_MODULE, tmp_path)
    assert (tmp_path / "mod.pyi").read_text() == SPECIAL_STUB


NAMED_ITEMS = """from collections.abc import Iterator
from typing import NewType

Word = NewType("Word", str)


class Words:
    def __init__(self, text: str) -> None:
        self.text: str = text

    def __iter__(self) -> Iterator[Word]:
        for part in self.text.split():
            yield Word(part)
"""

NAMED_ITEMS_STUB = """from collections.abc import Iterator
from typing import NewType
Word = NewType("Word", str)


class Words:
    text: str

    def __init__(self, text: str) -> None: ...
    def __iter__(self) -> Iterator[Word]: ...
"""


def test_the_stub_declares_the_type_an_iterator_gives(tmp_path: Path) -> None:
    build_extension(NAMED_ITEMS, tmp_path)
    assert (tmp_path / "mod.pyi").read_text() == NAMED_ITEMS_STUB


CONSTANTS = """from typing import NewType

__all__ = ["LIMIT", "NAMES", "OWNER", "RATIO", "SPACES", "doubled"]

UserId = NewType("UserId", int)
LIMIT = 3
RATIO: float = 0.5
NAMES: tuple[str, ...] = ("a", "b")
SPACES = frozenset((" ", "\\t"))
OWNER = UserId(LIMIT + 4)
HIDDEN = 1


def doubled(n: int) -> int:
    return n * 2
"""

CONSTANTS_STUB = """from typing import NewType
UserId = NewType("UserId", int)


__all__ = ["LIMIT", "NAMES", "OWNER", "RATIO", "SPACES", "doubled"]


LIMIT: int
RATIO: float
NAMES: tuple[str, ...]
SPACES: frozenset[str]
OWNER: UserId


def doubled(n: int) -> int: ...
"""

READ_CONSTANTS = """import mod

print(mod.LIMIT, mod.RATIO, mod.NAMES, sorted(mod.SPACES), mod.OWNER, mod.doubled(4), hasattr(mod, "HIDDEN"))
"""


def test_a_listed_constant_is_a_value_of_the_module(tmp_path: Path) -> None:
    build_extension(CONSTANTS, tmp_path)
    assert (tmp_path / "mod.pyi").read_text() == CONSTANTS_STUB
    shown = run_importing(READ_CONSTANTS, tmp_path).stdout
    assert shown == "3 0.5 ('a', 'b') ['\\t', ' '] 7 8 False\n"


SETTER = """from typing import Self

from typethon import inout


class Heat:
    def __init__(self, kelvin: float) -> None:
        self.kelvin: float = kelvin

    @property
    def celsius(self) -> float:
        return self.kelvin - 273.0

    @celsius.setter
    def celsius(self: inout[Self], value: float) -> None:
        self.kelvin = value + 273.0
"""

SETTER_STUB = """class Heat:
    kelvin: float

    def __init__(self, kelvin: float) -> None: ...
    @property
    def celsius(self) -> float: ...
    @celsius.setter
    def celsius(self, value: float) -> None: ...
"""


def test_the_stub_shows_the_setter_after_its_property(tmp_path: Path) -> None:
    build_extension(SETTER, tmp_path)
    assert (tmp_path / "mod.pyi").read_text() == SETTER_STUB
