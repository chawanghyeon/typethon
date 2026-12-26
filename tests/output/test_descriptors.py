import resource
import subprocess
import sys
from pathlib import Path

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


def limited() -> None:
    resource.setrlimit(resource.RLIMIT_NOFILE, (FILES, FILES))


def printed(*command: str) -> str:
    done = subprocess.run(command, check=False, capture_output=True, text=True, preexec_fn=limited)
    assert done.returncode == 0, done.stderr
    return done.stdout


def test_a_child_that_cannot_start_for_lack_of_files_raises_an_error(tmp_path: Path) -> None:
    source = tmp_path / "starved.py"
    source.write_text(STARVED)
    exe = build_program(STARVED, tmp_path)
    assert printed(str(exe)) == printed(sys.executable, str(source))
