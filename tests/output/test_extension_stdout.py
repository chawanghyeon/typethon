from pathlib import Path

from support.native import both

PRINTS = """import sys


def parts() -> None:
    print("a", end="")
    print("")
    print()
    print("b", "", "c", sep="")
    print("d", 1, 2.5, sep="-", end="!\\n")
    print("e", "", file=sys.stdout, flush=True)


def told(text: str) -> str:
    print(text)
    return "printed"


def flushing(text: str) -> str:
    print(text, flush=True)
    return "flushed"


def raw(text: str) -> int:
    return sys.stdout.write(text)


def flushed() -> None:
    sys.stdout.flush()


def caught(text: str) -> str:
    try:
        sys.stdout.write(text)
    except AttributeError as e:
        return str(e)
    return "written"
"""

RECORDS = """import sys

import mod


class Recorder:
    def __init__(self):
        self.seen = []

    def write(self, text):
        self.seen.append(text)
        return len(text)

    def flush(self):
        self.seen.append("<flush>")


real, sys.stdout = sys.stdout, Recorder()
mod.parts()
mod.told("")
count = mod.raw("")
seen, sys.stdout = sys.stdout.seen, real
print(seen, count)
"""

LOST = """import sys

import mod

real = sys.stdout
for state in ("none", "gone"):
    for call in (mod.told, mod.flushing, mod.raw, lambda _: mod.flushed(), mod.caught):
        if state == "none":
            sys.stdout = None
        else:
            del sys.stdout
        try:
            got = call("text")
        except Exception as e:
            got = f"{type(e).__name__}: {e}"
        sys.stdout = real
        print(state, got)
"""


def test_each_part_of_a_print_is_written_also_an_empty_one(tmp_path: Path) -> None:
    got, want = both(tmp_path, PRINTS, RECORDS)
    assert got == want


def test_a_sys_stdout_that_is_none_or_gone_fails_as_in_python(tmp_path: Path) -> None:
    got, want = both(tmp_path, PRINTS, LOST)
    assert got == want
