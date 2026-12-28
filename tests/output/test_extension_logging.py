from pathlib import Path

from support.native import both
from support.sanitized_module import sanitized_lines

HANDLERS = """import logging
import sys


def begin(name: str) -> None:
    out = logging.StreamHandler(sys.stdout)
    out.setFormatter(logging.Formatter("%(name)s %(message)s"))
    log = logging.getLogger(name)
    log.setLevel(logging.INFO)
    log.addHandler(out)


def tell(name: str, text: str) -> None:
    logging.getLogger(name).info(text)
    print("printed", text)
"""

STREAMS = """import contextlib
import io
import sys

import mod


class Recorder:
    def __init__(self):
        self.seen = []

    def write(self, text):
        self.seen.append(text)


mod.begin("first")
mod.tell("first", "one")
buf, recorder = io.StringIO(), Recorder()
with contextlib.redirect_stdout(buf):
    mod.tell("first", "two")
    mod.begin("second")
    mod.begin("second")
with contextlib.redirect_stdout(recorder):
    mod.begin("third")
mod.tell("second", "three")
mod.tell("third", "four")
print(repr(buf.getvalue()), recorder.seen)
del sys.stdout
try:
    mod.begin("fourth")
except AttributeError as e:
    sys.__stdout__.write(f"{e}\\n")
sys.stdout = sys.__stdout__
mod.tell("first", "five")
"""


def test_a_log_handler_keeps_the_sys_stdout_it_was_made_with(tmp_path: Path) -> None:
    got, want = both(tmp_path, HANDLERS, STREAMS)
    assert got == want
    assert sanitized_lines(HANDLERS, STREAMS, tmp_path / "address") == want.splitlines()
