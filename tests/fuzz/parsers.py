import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from fuzz.inputs import broken_containers, damaged_texts
from support import native

READERS = Path(__file__).parent / "readers"
MAKERS: dict[str, Callable[[int, int], list[str]]] = {"texts": damaged_texts, "containers": broken_containers}
SECONDS = 300
NOT_HELD = re.compile(
    r"fit in (the )?64 bits|it has no|cannot be held by Any|Invalid \\+uXXXX escape|typethon reads |MemoryError"
)
TOO_LARGE = re.compile(r"==\d+==WARNING: AddressSanitizer failed to allocate .*\n")
ONLY_IN_CPYTHON = re.compile(r"\\ud[89a-f]|datetime\.|redefinition of group", re.IGNORECASE)
REFUSED_ALIKE = ("literal", "tree", *(("format",) if sys.version_info >= (3, 12) else ()))
SPECS = ("template", "whole", "real", "text")
AS_LIST = str.maketrans("()", "[]")
OTHER_DIGIT = "٣".encode().hex()
GROUPED_FRACTION = re.compile(r"\.[0-9]*[,_]")
FAILED = re.compile(r"\w+ \w*(Error|Exception) ")


def read(given: str) -> str:
    return bytes.fromhex(given).decode("utf-8", "replace")


def expected(line: str, got: str, want: str) -> bool:
    kind, _, given = line.partition(" ")
    if got == want or NOT_HELD.search(got) or ONLY_IN_CPYTHON.search(want):
        return True
    if kind == "format" and OTHER_DIGIT in given and got.startswith("format ValueError "):
        return True
    if (kind in SPECS and OTHER_DIGIT in given) or got.startswith("tar UnicodeDecodeError"):
        return True
    if kind in SPECS and sys.version_info >= (3, 14) and GROUPED_FRACTION.search(read(given)):
        return True
    if kind == "literal" and got == want.translate(AS_LIST).replace(",]", "]"):
        return True
    return kind in REFUSED_ALIKE and FAILED.match(got) is not None and FAILED.match(want) is not None


def compare(name: str, seed: int, count: int, folder: Path) -> list[str]:
    program, lines = READERS / f"{name}.py", MAKERS[name](seed, count)
    given = folder / f"{name}.txt"
    given.write_text("\n".join(lines) + "\n")
    exe = native.build_program(program.read_text(), folder, name, origin=native.origin_of(program))
    settings = {**os.environ, "ASAN_OPTIONS": "allocator_may_return_null=1"}
    done, want = (
        subprocess.run(
            command, check=False, capture_output=True, encoding="utf-8", errors="replace", timeout=SECONDS, env=settings
        )
        for command in ([exe, given], [sys.executable, "-W", "ignore", program, given])
    )
    if (done.returncode, TOO_LARGE.sub("", done.stderr), want.returncode) != (0, "", 0):
        return [done.stderr[-4000:], want.stderr[-1000:]]
    answers = zip(lines, done.stdout.split("\n"), want.stdout.split("\n"), strict=False)
    wrong = [(line, a, b) for line, a, b in answers if not expected(line, a, b)]
    return [f"{bytes.fromhex(line.partition(' ')[2])!r}\n  typethon {a}\n  CPython  {b}" for line, a, b in wrong]


def compare_all(seed: int, count: int) -> int:
    with tempfile.TemporaryDirectory() as folder:
        wrong = [found for name in MAKERS for found in compare(name, seed, count, Path(folder))]
    print("\n".join([*wrong, f"{len(MAKERS) * count - len(wrong)}/{len(MAKERS) * count} read alike"]))
    return 1 if wrong else 0
