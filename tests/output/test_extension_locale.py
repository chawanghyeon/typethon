from pathlib import Path

from support.native import both

BYTE_METHODS = """def shown(data: bytes) -> list[bool]:
    return [data.isalpha(), data.isalnum(), data.isspace(), data.isdigit(), data.islower(), data.isupper()]


def changed(data: bytes) -> bytes:
    return data.lower() + data.strip()
"""

BYTE_CALLS = """import locale

import mod

for name in ("en_US.UTF-8", "en_US.ISO8859-1", "C"):
    try:
        locale.setlocale(locale.LC_CTYPE, name)
    except locale.Error:
        pass
    print([byte for byte in range(256) if any(mod.shown(bytes([byte])))])
    print(mod.shown(b"\\xe9"), mod.shown(b"\\xa0"), mod.changed(b"\\xa0\\xc9A \\x85"))
"""


def test_the_locale_of_the_interpreter_changes_no_bytes_method(tmp_path: Path) -> None:
    got, want = both(tmp_path, BYTE_METHODS, BYTE_CALLS)
    assert got == want


NUMBERS = """import json
from decimal import Decimal


def read(text: str) -> float:
    return float(text)


def from_json(text: str) -> list[float]:
    xs: list[float] = json.loads(text)
    return xs


def others() -> str:
    return f"{float(Decimal('2.75'))} {float.fromhex('0x1.8p1')} {float.fromhex('-.8p0')} {float(b'0.5')}"


def shown(x: float) -> str:
    return f"{x} {x!r} {x:.3f} {x:g} {x:.4e} {x:.30E} {x:,.2f} {x:#.0e} {x:.1%}" + " %.3e" % x


def rounded(x: float, n: int) -> float:
    return round(x, n)


def dumped(xs: list[float]) -> str:
    return json.dumps(xs)
"""

NUMBER_CALLS = """import locale

import mod

for name in ("C", "de_DE.UTF-8", "fr_FR.UTF-8", "ps_AF.UTF-8", "fa_IR.UTF-8"):
    try:
        locale.setlocale(locale.LC_NUMERIC, name)
    except locale.Error:
        continue
    print(mod.others(), [mod.read(text) for text in ("1.5", " -0.125 ", ".5", "-.5e-3", "7.", "1e400", "-inf", "3")])
    print(mod.from_json("[0.1, 1.5e-3, 2.25e2, 123456789012345678901234567890.5]"))
    for x in (1234.5, 2.5e-310, 1.2345e-315, 5e-324, 2.2250738585072009e-308, 1e100, 0.1 + 0.2, -1e22 / 3):
        print(mod.shown(x), mod.dumped([x]))
    for x, n in ((2.675, 2), (1.005e200, -198), (123456789012345678.5, -3), (5.5e-20, 20), (1e22 / 3, -5)):
        print(mod.rounded(x, n))
"""


def test_the_locale_of_the_interpreter_changes_no_number(tmp_path: Path) -> None:
    got, want = both(tmp_path, NUMBERS, NUMBER_CALLS)
    assert got == want
