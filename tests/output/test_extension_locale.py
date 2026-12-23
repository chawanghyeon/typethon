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
