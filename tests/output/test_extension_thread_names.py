from pathlib import Path

from support.native import both

LOGS = """import logging
import sys


def begin() -> None:
    logging.basicConfig(stream=sys.stdout, level=logging.INFO, format="%(processName)s|%(threadName)s|%(message)s")


def work(n: int) -> None:
    logging.getLogger("work").info("step %d", n)
"""

THREADS = """import multiprocessing
import threading

import mod

mod.begin()
mod.work(0)
for name in ("worker-1", "작업"):
    t = threading.Thread(target=mod.work, args=(1,), name=name)
    t.start()
    t.join()
threading.current_thread().name = "renamed"
multiprocessing.current_process().name = "parent"
mod.work(2)
"""


def test_a_log_record_names_the_thread_and_the_process_of_python(tmp_path: Path) -> None:
    got, want = both(tmp_path, LOGS, THREADS)
    assert got == want
