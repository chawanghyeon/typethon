import os
import struct
import subprocess
from pathlib import Path

import pytest
from support.native import GUARD, TIMEOUT, build_program

BROKEN = b"a\xffb\xe9"
REFUSED = "UnicodeDecodeError 'utf-8' codec can't decode byte 0xff in position {at}: invalid start byte"
READS = {
    "argv": ("import sys", "sys.argv[1]", 1),
    "getenv": ("import os", 'os.getenv("BROKEN")', 1),
    "environ_item": ("import os", 'os.environ["BROKEN"]', 1),
    "environ_get": ("import os", 'os.environ.get("BROKEN", "")', 1),
    "environ_items": ("import os", '[v for k, v in os.environ.items() if k == "BROKEN"]', 8),
    "environ_copy": ("import os", 'dict(os.environ)["BROKEN"]', 8),
    "readlink": ("import os", 'os.readlink("link")', 1),
    "path_readlink": ("from pathlib import Path", 'str(Path("link").readlink())', 1),
    "expanduser": ("import os", 'os.path.expanduser("~/x")', 6),
    "zone_name": ("from zoneinfo import ZoneInfo", 'ZoneInfo("Named").key', 1),
    "zone_rule": ("from zoneinfo import ZoneInfo", 'ZoneInfo("Ruled").key', 1),
}
PROGRAM = """{imports}


def main() -> None:
    try:
        x = {read}
        print(ascii(x))
    except UnicodeDecodeError as e:
        print(type(e).__name__, e)
"""


def zone_file(name: bytes, rule: bytes) -> bytes:
    head = b"TZif2" + bytes(15) + struct.pack(">6I", 0, 0, 0, 0, 1, len(name) + 1)
    return (head + struct.pack(">iBB", 0, 0, 0) + name + b"\0") * 2 + b"\n" + rule + b"\n"


@pytest.mark.parametrize("name", READS)
def test_broken_text_of_the_system_is_refused(name: str, tmp_path: Path) -> None:
    imports, read, at = READS[name]
    exe = build_program(PROGRAM.format(imports=imports, read=read) + GUARD, tmp_path)
    os.symlink(BROKEN, bytes(tmp_path / "link"))
    (tmp_path / "Named").write_bytes(zone_file(BROKEN, b"UTC0"))
    (tmp_path / "Ruled").write_bytes(zone_file(b"UTC", BROKEN + b"0"))
    env = {
        b"PATH": os.environb[b"PATH"],
        b"PYTHONTZPATH": bytes(tmp_path),
        b"BROKEN": BROKEN,
        b"HOME": b"/home/" + BROKEN[1:],
    }
    given = [bytes(exe), *([BROKEN] if name == "argv" else [])]
    done = subprocess.run(given, cwd=tmp_path, env=env, check=False, capture_output=True, text=True, timeout=TIMEOUT)
    assert (done.returncode, done.stdout, done.stderr) == (0, REFUSED.format(at=at) + "\n", "")
