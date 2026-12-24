from pathlib import Path

from support.native import both

SOURCE = """from typethon import inout, own


def flip(buf: bytearray) -> bytearray:
    return bytearray(255 - b for b in buf)


def grow(buf: inout[bytearray], n: int) -> int:
    for i in range(n):
        buf.append(i)
    return len(buf)


def kept(buf: own[bytearray]) -> list[bytearray]:
    return [buf, bytearray(b"x")]
"""
CALLS = """import mod
buf = bytearray(b"zz")
print(mod.flip(buf), mod.grow(buf, 3), buf, mod.kept(buf))
try:
    mod.grow(buf, 256 + 1)
except ValueError as err:
    print(err, len(buf))
"""


def test_a_bytearray_crosses_as_python_s_and_a_change_reaches_the_caller(tmp_path: Path) -> None:
    got, want = both(tmp_path, SOURCE, CALLS)
    assert got == want
