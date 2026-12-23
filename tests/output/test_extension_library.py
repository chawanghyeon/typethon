from pathlib import Path

import pytest
from support.native import both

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
