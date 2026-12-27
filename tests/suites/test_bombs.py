import io
import subprocess
import sys
import zipfile
from pathlib import Path

from support.native import GUARD, build_program

READER = f"""
import sys
import xml.etree.ElementTree as ET
import zipfile


def main() -> None:
    with zipfile.ZipFile(sys.argv[1]) as z:
        with z.open("a") as f:
            print(f.read(10), f.readline()[:4])
        try:
            z.read("b")
        except zipfile.BadZipFile as e:
            print(e)
    tree = ET.parse(sys.argv[2])
    deep = tree.getroot()
    print(len(deep.findall(".//a")), len([e.tag for e in deep.iter("a")]))
    try:
        ET.parse(sys.argv[3])
    except ET.ParseError as e:
        print(str(e)[:42])
{GUARD}"""
SIZE = 200_000_000
DEEP = 6000
MOST_BYTES = 60_000_000
MEASURE = """import resource, subprocess, sys
subprocess.run(sys.argv[1:], check=True)
print(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss, file=sys.stderr)
"""


def most_memory(exe: Path, *args: str) -> tuple[str, int]:
    command = [sys.executable, "-c", MEASURE, str(exe), *args]
    done = subprocess.run(command, check=True, capture_output=True, text=True)
    return done.stdout, int(done.stderr) * (1 if sys.platform == "darwin" else 1024)


def bomb() -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in ("a", "b"):
            with z.open(name, "w") as member:
                for _ in range(SIZE // 1_000_000):
                    member.write(b"line\n" * 200_000)
    data = bytearray(out.getvalue())
    at = data.rindex(b"PK\x01\x02")
    data[at + 24 : at + 28] = (10).to_bytes(4, "little")
    return bytes(data)


def test_a_small_document_or_archive_is_read_in_little_memory(tmp_path: Path) -> None:
    given = [tmp_path / name for name in ("a.zip", "deep.xml", "grows.xml")]
    given[0].write_bytes(bomb())
    given[1].write_text("<a>" * DEEP + "</a>" * DEEP)
    given[2].write_text(f'<!DOCTYPE a [<!ENTITY n "{"x" * 100_000}">]><a>{"&n;" * 25_000}</a>')
    said, used = most_memory(build_program(READER, tmp_path, sanitize=False), *map(str, given))
    assert said.splitlines()[:2] == ["b'line\\nline\\n' b'line'", "Bad CRC-32 for file 'b'"]
    assert said.splitlines()[2:] == [f"{DEEP - 1} {DEEP}", "limit on input amplification factor (from "]
    assert used < MOST_BYTES
