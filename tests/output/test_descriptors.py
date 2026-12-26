import resource
import subprocess
import sys
from pathlib import Path

import pytest
from support.native import build_program

FILES = 64
STARVED = """import os
import subprocess


def full() -> list[int]:
    held: list[int] = []
    while True:
        try:
            held.append(os.open("/dev/null", os.O_RDONLY))
        except OSError:
            return held


def started(free: int) -> str:
    held = full()
    for fd in held[:free]:
        os.close(fd)
    said = "fine"
    try:
        subprocess.run(["true"], capture_output=True)
    except OSError as e:
        said = f"{type(e).__name__} {e} {e.errno} {e.filename}"
    for fd in held[free:]:
        os.close(fd)
    left = full()
    for fd in left:
        os.close(fd)
    return f"{free} {said} {len(left) == len(held)}"


def main() -> None:
    for free in range(8):
        print(started(free))
    print(subprocess.run(["true"], capture_output=True).returncode)


if __name__ == "__main__":
    main()
"""
STREAMS = """import os
import subprocess
import tempfile


def full() -> list[int]:
    held: list[int] = []
    while True:
        try:
            held.append(os.open("/dev/null", os.O_RDONLY))
        except OSError:
            return held


def close(held: list[int]) -> None:
    for fd in held:
        os.close(fd)


def without_null() -> str:
    held = full()
    said = "ran"
    try:
        subprocess.run(["true"], stdout=subprocess.DEVNULL)
    except OSError as e:
        said = f"{e} {e.filename}"
    close(held)
    return said


def into(path: str) -> str:
    said = "ran"
    with open(path, "w") as log:
        held = full()
        close(held[:2])
        try:
            subprocess.run(["echo", "for the file"], stdout=log)
        except OSError as e:
            said = str(e)
        close(held[2:])
    with open(path) as shown:
        return said + repr(shown.read())


def talked() -> str:
    p = subprocess.Popen(["echo", "hi"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    held = full()
    said = ""
    try:
        said = str(p.communicate())
    except OSError as e:
        said = str(e)
    close(held)
    return said


def main() -> None:
    with tempfile.TemporaryDirectory() as base:
        print(without_null())
        print(into(base + "/log"))
        print(talked())


if __name__ == "__main__":
    main()
"""


def limited() -> None:
    resource.setrlimit(resource.RLIMIT_NOFILE, (FILES, FILES))


def printed(*command: str) -> str:
    done = subprocess.run(command, check=False, capture_output=True, text=True, preexec_fn=limited)
    assert done.returncode == 0, done.stderr
    return done.stdout


@pytest.mark.parametrize("program", [STARVED, STREAMS])
def test_a_child_that_cannot_start_for_lack_of_files_raises_an_error(program: str, tmp_path: Path) -> None:
    source = tmp_path / "starved.py"
    source.write_text(program)
    exe = build_program(program, tmp_path)
    assert printed(str(exe)) == printed(sys.executable, str(source))
