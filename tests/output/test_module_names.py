from pathlib import Path

import pytest
from support.native import both, build_extension, run_importing
from support.wheels import entered, unpacked

NEW_TYPES = """from dataclasses import dataclass, field
from typing import NamedTuple, NewType

Id = NewType("Id", int)
FOUR = Id(4)


@dataclass
class Rec:
    id: Id = Id(5)
    other: Id = field(default=FOUR, kw_only=True)


class Row(NamedTuple):
    id: Id = Id(3)
    pair: tuple[int, str] = (1, "a")


def shown(id: Id = Id(4), pair: tuple[int, str] = (2, "x"), most: Id = FOUR) -> str:
    return f"{id} {pair} {most}"


def rec() -> Rec:
    return Rec()


def row() -> Row:
    return Row()
"""
NEW_TYPES_CALLER = """import inspect
from mod import Rec, Row, rec, row, shown
print(shown(), shown(7, (1, "y"), 2), rec(), Rec(), Rec(1, other=2), row(), Row())
print([str(p.default) for f in (shown, Rec) for p in inspect.signature(f).parameters.values()])
"""
CONSTANTS = """from dataclasses import dataclass
from typing import ClassVar


@dataclass
class Item:
    LIMITS = (1, 2.5, "x")
    KIND = "item"
    TEXT: ClassVar[str | None] = None
    BIG: ClassVar[float] = float("inf")
    RAW = b"z"
    n: int = 1

    def limit(self) -> float:
        return self.LIMITS[1]


class Sub(Item):
    EXTRA = -1


class Failed(Exception):
    CODE = 7

    def __init__(self, n: int) -> None:
        super().__init__(n)
        self.n: int = n


def fail() -> None:
    raise Failed(3)
"""
CONSTANTS_CALLER = """from mod import Failed, Item, Sub
for held in (Item, Sub, Item(), Sub(3)):
    print(held.LIMITS, held.KIND, held.TEXT, held.BIG, held.RAW)
print(Sub.EXTRA, Sub(2).EXTRA, Item().limit(), Sub(1).limit(), Item(), Sub(3), Failed.CODE)
"""
MIXED_DEFAULTS = """from dataclasses import dataclass
from typing import Any


@dataclass
class Plan:
    name: str
    steps: tuple[int, ...] = (1, 2)
    tags: tuple[str, ...] = ()
    size: int | str = "small"
    ratio: float | str | None = 1.5


def total(xs: tuple[int, ...] = (1, 2, 3), scale: int = 1) -> int:
    return sum(xs) * scale


def joined(words: tuple[str, ...] = ("a", "bc"), pairs: tuple[tuple[int, str], ...] = ((1, "x"), (2, "y"))) -> str:
    return "-".join(words) + str(pairs)


def shown(x: int | str = 3, y: str | float = "why", z: int | str | None = None, w: int | list[int] = []) -> str:
    return f"{x!r} {y!r} {z!r} {w!r}"


def held(x: Any = [], y: Any = {}, z: Any = "z") -> str:
    return f"{x} {y} {z}"
"""
MIXED_DEFAULTS_CALLER = """import mod
for _ in range(3):
    print(mod.total(), mod.total(scale=2), mod.total((5, 6)), mod.joined(), mod.joined(("z",)))
    print(mod.shown(), mod.shown("x"), mod.shown(y=0.5), mod.shown(z="z"), mod.shown(z=4, w=5), mod.shown(w=[1]))
    print(mod.held(), mod.held(1), mod.held(y=[2]))
print(mod.Plan("a"), mod.Plan("b", tags=("x",)), mod.Plan("c", (9,), size=3, ratio=None))
print(mod.Plan("d") == mod.Plan("d", (1, 2), (), "small", 1.5))
"""
SAME_NAMES = {
    "src/v/__init__.py": "",
    "src/v/ids.py": """from typing import NewType

Key = NewType("Key", int)


def key(n: int) -> Key:
    return Key(n)
""",
    "src/v/rows.py": """from dataclasses import dataclass, field

from v.ids import Key as KeyId, key


@dataclass
class Key:
    name: str
    rest: list[int] = field(default_factory=list)


@dataclass
class Row:
    id: KeyId
    key: Key


def row(n: int) -> Row:
    return Row(key(n), Key(f"k{n}"))
""",
}
SAME_NAMES_CALLER = """import dataclasses, pickle, typing
import v.ids, v.rows as rows
print(rows.row(1), rows.Row(2, rows.Key("z")), rows.Key("z") == rows.Key("z"), v.ids.key(3))
print([f.name for f in dataclasses.fields(rows.Key)], dataclasses.asdict(rows.row(5)))
print(pickle.loads(pickle.dumps(rows.row(4))), typing.get_type_hints(rows.Row)["key"] is rows.Key)
"""


MADE_DEFAULTS = """from dataclasses import dataclass
from datetime import date, time, timedelta
from decimal import Decimal
from pathlib import Path

ZERO = Decimal("0.0")
WAIT = timedelta(seconds=30)


class Rate:
    def __init__(self, percent: Decimal = Decimal("7.5"), start: time = time(9, 0)) -> None:
        self.percent: Decimal = percent
        self.start: time = start

    def of(self, net: Decimal, off: Decimal = ZERO) -> Decimal:
        return net * self.percent - off

    def shown(self, at: Path = Path("a/b")) -> str:
        return str(at / self.start.isoformat())


@dataclass
class Row:
    name: str
    price: Decimal = Decimal("0.5")
    wait: timedelta | None = WAIT
    opens: time = time(hour=9)


def taxed(net: Decimal, rate: Decimal = Decimal("0.2")) -> Decimal:
    return net * (1 + rate)


def opens(at: time | None = time(9, 0), day: date = date(2024, 2, 29)) -> str:
    return f"{at} {day}"


def waits(most: timedelta | None = WAIT) -> str:
    return "no limit" if most is None else str(most)


def reset() -> None:
    global ZERO
    ZERO = Decimal(9)


def label(x: int | Decimal = ZERO, y: Decimal | None = ZERO) -> str:
    return f"{x} {y}"
"""
MADE_DEFAULTS_CALLER = """from datetime import date
from decimal import Decimal
from pathlib import Path

import mod

for _ in range(2):
    print(mod.taxed(Decimal(10)), mod.taxed(Decimal(10), rate=Decimal(1)), mod.opens(), mod.opens(None))
    print(mod.opens(day=date(2020, 1, 1)), mod.waits(), mod.waits(None), mod.label(), mod.label(1), mod.label(y=None))
    r = mod.Rate()
    print(r.percent, r.start, r.of(Decimal(3)), r.of(Decimal(3), Decimal(1)), r.shown(), r.shown(Path("x")))
    mod.reset()
    print(mod.Row("a"), mod.Row("a", wait=None), mod.Row("a") == mod.Row("a", Decimal("0.50")), mod.Row.price)
"""


@pytest.mark.parametrize(
    "module, caller",
    [
        (NEW_TYPES, NEW_TYPES_CALLER),
        (CONSTANTS, CONSTANTS_CALLER),
        (MIXED_DEFAULTS, MIXED_DEFAULTS_CALLER),
        (MADE_DEFAULTS, MADE_DEFAULTS_CALLER),
    ],
)
def test_defaults_and_class_constants_are_the_values_cpython_has(tmp_path: Path, module: str, caller: str) -> None:
    got, want = both(tmp_path, module, caller)
    assert got == want


def test_a_class_may_have_the_name_of_a_type_of_another_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    listed = '[tool.typethon]\nmodules = ["src/v/ids.py", "src/v/rows.py"]\n'
    project = {"pyproject.toml": f'[project]\nname = "proj"\nversion = "1"\n\n{listed}', **SAME_NAMES}
    entered(tmp_path, monkeypatch, project)
    got = run_importing(SAME_NAMES_CALLER, unpacked(tmp_path))
    want = run_importing(SAME_NAMES_CALLER, Path.cwd() / "src")
    assert (got.stdout, got.stderr) == (want.stdout, "")


TOP_CONSTANTS = """import math
import re
from typing import Literal

Kind = Literal["a", "b"]
VERSION = "1.0"
SUFFIXES: frozenset[str] = frozenset({".txt", ".csv"})
SIZES: tuple[int, ...] = (1, 2)
TURN = 2 * math.pi
RAW = b"x"
WORD = re.compile("a+")
TABLE = {"a": 1}
_LEAST = -3


def least(kind: Kind) -> int:
    return _LEAST * TABLE[kind] if WORD.search(kind) else 0
"""
TOP_CONSTANTS_CALLER = """import mod
print(mod.VERSION, sorted(mod.SUFFIXES), mod.SIZES, mod.TURN, mod.RAW, mod.least("a"))
"""
TOP_CONSTANTS_STUB = """from typing import Literal


VERSION: str
SUFFIXES: frozenset[str]
SIZES: tuple[int, ...]
TURN: float
RAW: bytes


def least(kind: Literal['a', 'b']) -> int: ...
"""


def test_python_sees_each_public_constant_of_a_module(tmp_path: Path) -> None:
    got, want = both(tmp_path, TOP_CONSTANTS, TOP_CONSTANTS_CALLER)
    assert got == want
    assert next((tmp_path / "compiled").rglob("*.pyi")).read_text() == TOP_CONSTANTS_STUB


FILE_CONSTANTS = {
    "src/v/__init__.py": "",
    "src/v/base.py": 'LIMIT = 3\nNAMES = ["a"]\n\n\ndef first() -> str:\n    return NAMES[0]\n',
    "src/v/other.py": """from v.base import LIMIT, first
from v.plain import DEPTH

STEP = LIMIT * 2
ROWS = [1]


def run() -> str:
    return f"{first()} {STEP} {DEPTH} {ROWS}"
""",
    "src/v/plain.py": "DEPTH = 7\n",
}
FILE_CONSTANTS_CALLER = """from v import base, other
print(base.LIMIT, other.LIMIT, other.STEP, other.DEPTH, other.run())
"""


@pytest.mark.parametrize("listed", ['"src/v/base.py", "src/v/other.py"', '"src/v/other.py"'])
def test_a_constant_of_another_file_is_one_of_the_file_that_imports_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, listed: str
) -> None:
    head = f'[project]\nname = "proj"\nversion = "1"\n\n[tool.typethon]\nmodules = [{listed}]\n'
    entered(tmp_path, monkeypatch, {"pyproject.toml": head, **FILE_CONSTANTS})
    got = run_importing(FILE_CONSTANTS_CALLER, unpacked(tmp_path))
    want = run_importing(FILE_CONSTANTS_CALLER, Path.cwd() / "src")
    assert (got.stdout, got.stderr) == (want.stdout, "")


HINTS = """from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import ClassVar, Literal, NamedTuple


class Point(NamedTuple):
    x: int
    y: float = 0.5


class Bill(NamedTuple):
    price: Decimal
    at: Point
    where: Path | None = None
    kind: Literal["sent", "paid"] = "sent"


class Box:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __repr__(self) -> str:
        return f"Box({self.n})"

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Box) and self.n == other.n


@dataclass
class Item:
    KIND: ClassVar[str] = "item"
    name: str
    at: Point
    box: Box
    LIMIT: ClassVar[int] = 3
    PLAIN = 1
    tags: tuple[str, ...] = field(default=(), kw_only=True)


def bill(text: str) -> Bill:
    return Bill(Decimal(text), Point(1))


def item(name: str) -> Item:
    return Item(name, Point(1), Box(2), tags=(Item.KIND,))
"""
HINTS_CALLER = """import dataclasses, typing
import mod
print(mod.bill("1.50"), mod.item("a"), [f.name for f in dataclasses.fields(mod.Item)], mod.Item.__match_args__)
for made in (mod.Point, mod.Bill, mod.Item):
    print(list(made.__annotations__), typing.get_type_hints(made))
print(typing.get_type_hints(mod.Bill)["at"] is mod.Point, typing.get_type_hints(mod.Item)["box"] is mod.Box)
"""


@pytest.mark.parametrize("opening", ["", "from __future__ import annotations\n\n"])
def test_the_type_hints_of_a_class_are_the_ones_cpython_gives(tmp_path: Path, opening: str) -> None:
    got, want = both(tmp_path, opening + HINTS, HINTS_CALLER)
    assert got == want


DOCS = '''"""The docs of the module.

  Indented.
"""

from dataclasses import dataclass
from typing import NamedTuple


class Thing:
    """A thing."""

    def __init__(self, n: int) -> None:
        """Make one."""
        self.n: int = n

    def size(self) -> int:
        """Its size.

        In whole parts.
        """
        return self.n

    @property
    def double(self) -> int:
        """Twice."""
        return self.n * 2

    @property
    def bare(self) -> int:
        return self.n


class Plain:
    def __init__(self) -> None:
        self.n: int = 0


@dataclass
class Rec:
    """A record."""

    n: int = 1


@dataclass
class Row:
    n: int
    name: str = "a"


class Pair(NamedTuple):
    """A pair."""

    a: int
    b: int


class Failure(Exception):
    """It failed."""


class Coded(Exception):
    """It has a code."""

    def __init__(self, code: int) -> None:
        super().__init__(f"code {code}")
        self.code: int = code


class Quiet(Exception):
    pass


def thing(n: int) -> Thing:
    """Give a "thing"."""
    return Thing(n)


def pair(n: int) -> Pair:
    return Pair(n, 2)
'''
DOCS_CALLER = """
import dataclasses

import mod

print([mod.__doc__, mod.thing.__doc__, mod.pair.__doc__])
print([mod.Thing.__doc__, mod.Thing.size.__doc__, mod.Thing.double.__doc__, mod.Thing.bare.__doc__])
print([mod.Plain.__doc__, mod.Rec.__doc__, mod.Row.__doc__, mod.Pair.__doc__])
print([mod.Failure.__doc__, mod.Coded.__doc__, mod.Quiet.__doc__, dataclasses.replace(mod.Rec(2)).__doc__])
"""


def test_docstrings_are_the_ones_cpython_keeps(tmp_path: Path) -> None:
    got, want = both(tmp_path, DOCS, DOCS_CALLER)
    assert got == want


OPTIONS = """
from dataclasses import dataclass
from typing import ClassVar


@dataclass(order=True)
class Version:
    KIND: ClassVar[str] = "v"
    major: int
    minor: int = 0


@dataclass(frozen=True, order=True)
class Tag:
    n: int


class Named:
    def __init__(self, *, name: str) -> None:
        self.name: str = name


class Point:
    def __init__(self, x: int, y: int = 0) -> None:
        self.x: int = x
        self.y: int = y
"""
OPTIONS_CALLER = """
import mod


def tried(f, *args, **given):
    try:
        print(f(*args, **given))
    except TypeError as e:
        print(e)


print(mod.Version.__dataclass_params__, mod.Tag.__dataclass_params__)
print(sorted([mod.Version(2), mod.Version(1, 3)]), mod.Tag(2) > mod.Tag(1))
tried(mod.Named, "x")
tried(mod.Point, 1, 2, 3)
tried(mod.Version, 1, 2, 3)
tried(mod.Point, 1, self=2)
"""


def test_a_class_names_its_options_and_counts_its_arguments_as_cpython_does(tmp_path: Path) -> None:
    got, want = both(tmp_path, OPTIONS, OPTIONS_CALLER)
    assert got == want


def test_the_stub_declares_a_class_constant_as_one(tmp_path: Path) -> None:
    build_extension(OPTIONS, tmp_path)
    stub = (tmp_path / "mod.pyi").read_text(encoding="utf-8")
    assert "from typing import ClassVar" in stub
    assert "    KIND: ClassVar[str]\n" in stub
