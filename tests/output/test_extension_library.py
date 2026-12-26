from pathlib import Path

import pytest
from support.native import both, build_extension, run_importing

PATTERNS = """import re

WORD = re.compile(r"[a-z]+")


class BadText(Exception):
    pass


def words(text: str) -> list[str]:
    return [m.group() for m in WORD.finditer(text)]


def first(text: str) -> str:
    found = re.search(r"\\d+", text)
    if found is None:
        raise BadText(f"no number in {text}")
    return found.group()
"""
PATTERN_CALLS = """import mod
print(mod.words("ab 1 cd"), mod.first("x12"), hasattr(mod, "RePattern"), hasattr(mod, "ReMatch"))
try:
    mod.first("x")
except mod.BadText as e:
    print(type(e).__name__, e)
"""
ENUMS = """from enum import Enum


class Color(Enum):
    RED = 1

    def label(self) -> str:
        return self.name.lower()


class Shelf:
    def __init__(self, size: int) -> None:
        self.size: int = size


def shown(value: int) -> str:
    return Color(value).label()
"""
ENUM_CALLS = "import mod\nprint(mod.shown(1), mod.Shelf(3).size, hasattr(mod, 'Color__label'))\n"
TEXTS = """import csv
import io
import json


def rows(text: str) -> list[list[str]]:
    return [row for row in csv.reader(io.StringIO(text))]


def dumped(names: list[str]) -> str:
    return json.dumps({"names": names})
"""
TEXT_CALLS = "import mod\nprint(mod.rows('a,b\\nc,\"d,e\"\\n'), mod.dumped(['x']), hasattr(mod, 'JsonValue'))\n"
SMALLEST = """def least(a: int, b: int, c: int) -> int:
    return min(a + 1, b, c)
"""
SMALLEST_CALLS = "import mod\nprint(mod.least(1, 5, 9), mod.least(9, 5, 1))\n"


@pytest.mark.parametrize(
    ("module", "calls"),
    [(PATTERNS, PATTERN_CALLS), (ENUMS, ENUM_CALLS), (TEXTS, TEXT_CALLS), (SMALLEST, SMALLEST_CALLS)],
    ids=["re", "enum", "text", "min"],
)
def test_a_module_exports_only_what_its_source_defines(module: str, calls: str, tmp_path: Path) -> None:
    got, want = both(tmp_path, module, calls)
    assert got == want


NAMED = """from typing import NewType

WEB_PORT = 8000
WEB_ROOT = "/api"
WEB_SEEN: list[int] = []
WebhookId = NewType("WebhookId", int)

__all__ = ["WEB_PORT", "WEB_ROOT", "address", "seen"]


def address(host: str) -> str:
    return f"{host}:{WEB_PORT}{WEB_ROOT}"


def seen(number: WebhookId) -> int:
    global WEB_SEEN
    WEB_SEEN.append(number)
    return len(WEB_SEEN)
"""
NAMED_CALLS = "import mod\nprint(mod.WEB_PORT, mod.WEB_ROOT, mod.address('a'), mod.seen(1), mod.seen(2))\n"


def test_a_module_exports_values_named_like_those_of_a_library(tmp_path: Path) -> None:
    got, want = both(tmp_path, NAMED, NAMED_CALLS)
    assert got == want


HIDDEN = """import io
from dataclasses import dataclass

from pydantic import BaseModel


class Site(BaseModel):
    url: str
    note: str | None = None

    def given(self) -> list[str]:
        return sorted(self.model_fields_set)


class Kept(io.StringIO):
    def __init__(self) -> None:
        super().__init__()
        self.lines: list[str] = []


@dataclass(frozen=True)
class Spot:
    x: int
    y: str


def make(text: str) -> Site:
    return Site.model_validate_json(text)
"""
HIDDEN_CALLS = """import copy, pickle, mod

site = mod.make('{"url": "a"}')
print(site, site.given(), [name for name in dir(site) if "$" in name])
print(copy.copy(site).given(), copy.deepcopy(site).given(), pickle.loads(pickle.dumps(site)).given())
print(copy.copy(mod.Spot(1, "a")), pickle.loads(pickle.dumps(mod.Spot(2, "b"))))
kept = mod.Kept()
kept.write("ab")
print(kept.getvalue(), kept.lines, [name for name in dir(kept) if "$" in name])
"""


def test_a_hidden_field_stays_inside_the_module_and_a_copy_keeps_it(tmp_path: Path) -> None:
    got, want = both(tmp_path, HIDDEN, HIDDEN_CALLS)
    assert got == want


def test_python_neither_gives_nor_copies_a_hidden_field(tmp_path: Path) -> None:
    build_extension(HIDDEN, tmp_path)
    calls = """import copy, mod
for call in (lambda: copy.copy(mod.Kept()), lambda: mod.Site(url="a", **{"$model_given": 7})):
    try:
        call()
    except TypeError as e:
        print(e)
"""
    assert run_importing(calls, tmp_path).stdout.splitlines() == [
        "cannot pickle 'Kept' object",
        "Site.__init__() got an unexpected keyword argument '$model_given'",
    ]
