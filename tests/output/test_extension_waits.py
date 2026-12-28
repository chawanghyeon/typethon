from pathlib import Path

import pytest
from support.native import both
from support.sanitized_module import sanitized_lines

ACCOUNTS = """import time
from collections.abc import Callable

from typethon import inout

BOOK: dict[str, int] = {}


class Account:
    def __init__(self, n: int) -> None:
        self.n: int = n


def transfer(a: inout[Account], b: inout[Account], by: int) -> None:
    global BOOK
    a.n -= by
    time.sleep(0.0005)
    b.n += by
    BOOK["moves"] = BOOK.get("moves", 0) + 1


def moves() -> int:
    return len(BOOK) and BOOK["moves"]


def say(a: inout[Account], text: str) -> None:
    a.n += 1
    print(text)


def many(n: int) -> None:
    print("x" * n)
    print(["y" * 1000 for _ in range(n // 1000)])


def add(a: inout[Account], seconds: float) -> int:
    a.n += 1
    time.sleep(seconds)
    return a.n


def seen(accounts: list[Account], call: Callable[[], int]) -> int:
    time.sleep(0.05)
    return sum(a.n for a in accounts) * 0 + call()


def book(name: str, seconds: float) -> int:
    global BOOK
    BOOK[name] = 1
    time.sleep(seconds)
    return len(BOOK)


def read(seconds: float) -> int:
    time.sleep(seconds)
    return len(BOOK)
"""
THREADS = """import sys, threading, time
import mod


def together(calls):
    said = []

    def run(f, args):
        try:
            f(*args)
        except Exception as e:
            said.append(repr(e))

    threads = [threading.Thread(target=run, args=(f, args)) for f, *args in calls]
    [t.start() for t in threads]
    [t.join() for t in threads]
    return said


"""
OVERLAPPING = """
a, b = mod.Account(100), mod.Account(100)
calls = [(mod.transfer, *pair, 1) for pair in ((a, b), (b, a)) for _ in range(20)]
print(together(calls), a.n, b.n, mod.moves())
"""
SLOW_OUTPUT = """
real, parts = sys.stdout, []


class Slow:
    def write(self, text):
        time.sleep(0.001)
        parts.append(text)

    def flush(self):
        time.sleep(0.001)


sys.stdout = Slow()
a = mod.Account(0)
said = together([(mod.say, a, "text") for _ in range(20)])
mod.many(200_000)
sys.stdout = real
print(said, a.n, len("".join(parts)), sorted(map(len, parts))[-2:])
"""
WATCHED = """
a = mod.Account(1)
print(together([(mod.seen, [a], lambda: 1), (mod.add, a, 0.0), (mod.seen, [a], lambda: 2), (mod.add, a, 0.0)]), a.n)
"""
FORKED = """
import os
import warnings

warnings.filterwarnings("ignore", "This process .* is multi-threaded", DeprecationWarning)


def child(call):
    sys.stdout.flush()
    pid = os.fork()
    if pid == 0:
        try:
            got = call()
        except RuntimeError:
            got = "taken"
        print(got, flush=True)
        os._exit(0)
    for _ in range(500):
        ended, status = os.waitpid(pid, os.WNOHANG)
        if ended:
            return status
        time.sleep(0.01)
    os.kill(pid, 9)
    os.waitpid(pid, 0)
    return "hung"


mod.book("a", 0.0)
reads = threading.Thread(target=mod.read, args=(0.5,))
reads.start()
time.sleep(0.1)
print(child(lambda: mod.book("b", 0.0)))
reads.join()
writes = threading.Thread(target=mod.book, args=("c", 0.5))
writes.start()
time.sleep(0.1)
print(child(lambda: (mod.book("d", 0.0), "taken")[1]))
writes.join()
"""


@pytest.mark.parametrize("caller", [OVERLAPPING, SLOW_OUTPUT, WATCHED, FORKED])
def test_a_call_waits_for_what_another_thread_holds(tmp_path: Path, caller: str) -> None:
    got, want = both(tmp_path, ACCOUNTS, THREADS + caller)
    assert got == want


LOGS = """import logging
import time
from collections.abc import Callable, Iterator

log = logging.getLogger("shop")


def begin(path: str) -> None:
    logging.basicConfig(filename=path, level=logging.INFO, format="%(name)s:%(levelname)s:%(message)s")


def sold(name: str, call: Callable[[str], int]) -> int:
    log.info("sold %s", name)
    got = call(name)
    log.info("got %d", got)
    return got


def each(n: int) -> Iterator[int]:
    for i in range(n):
        log.info("each %d", i)
        yield i


def slowly(n: int) -> int:
    log.warning("slow %d", n)
    time.sleep(0.05)
    log.warning("done")
    return n


def level(name: str) -> int:
    logging.getLogger(name).setLevel(logging.ERROR)
    return logging.getLogger(name).getEffectiveLevel()


def handlers(call: Callable[[str], int]) -> int:
    root = logging.getLogger()
    return len(root.handlers) + call("h")


def shown(n: int) -> Iterator[int]:
    for i in range(n):
        log.info("shown %d", len(logging.getLogger().handlers))
        yield i
"""
LOGS_CALLER = """import tempfile, threading, time
import mod

path = tempfile.mktemp()
mod.begin(path)
print(mod.sold("tea", lambda name: mod.sold(name + "!", lambda text: mod.level(text) + len(text))))
steps = mod.each(3)
print(next(steps), mod.level("other"), list(steps))
print(mod.handlers(len), list(mod.shown(2)))
start = time.monotonic()
threads = [threading.Thread(target=mod.slowly, args=(n,)) for n in range(10)]
[t.start() for t in threads]
[t.join() for t in threads]
print(time.monotonic() - start < 0.4)
with open(path) as f:
    lines = f.read().splitlines()
print(lines[:10], sorted(lines[10:]))
"""


def test_a_callback_and_another_thread_may_log_during_a_call_that_logs(tmp_path: Path) -> None:
    got, want = both(tmp_path, LOGS, LOGS_CALLER)
    assert got == want
    assert sanitized_lines(LOGS, LOGS_CALLER, tmp_path / "address") == want.splitlines()


CLOSED = """import time
from collections.abc import Callable, Iterator
from typing import Self

from typethon import inout

ITEMS: list[int] = [1, 2]


class Box:
    def __init__(self) -> None:
        self.items: list[int] = [1, 2]

    def __iter__(self) -> Iterator[int]:
        yield len(self.items)
        yield 0

    def each(self) -> Iterator[int]:
        for x in self.items:
            yield x

    def slow(self, f: Callable[[], None]) -> int:
        f()
        time.sleep(0.2)
        return len(self.items)

    def add(self: inout[Self], x: int) -> int:
        self.items.append(x)
        return len(self.items)


def counts(boxes: list[Box]) -> Iterator[int]:
    for b in boxes:
        yield len(b.items)


def every() -> Iterator[int]:
    i = 0
    while i < len(ITEMS):
        yield ITEMS[i]
        i += 1


def slow(f: Callable[[], None]) -> int:
    f()
    time.sleep(0.2)
    return len(ITEMS)


def grow(x: int) -> int:
    global ITEMS
    ITEMS.append(x)
    return len(ITEMS)
"""
CLOSED_INSIDE = """import threading
import mod


def inside(steps, call, change):
    ready, said = threading.Event(), []
    next(steps)

    def f():
        steps.close()
        ready.set()

    first = threading.Thread(target=call, args=(f,))
    first.start()
    ready.wait()
    try:
        said.append(change(3))
    except RuntimeError as e:
        said.append(repr(e))
    first.join()
    return said


box = mod.Box()
print(inside(box.each(), box.slow, box.add), inside(iter(box), box.slow, box.add))
print(inside(mod.counts([box]), box.slow, box.add), inside(mod.every(), mod.slow, mod.grow))
"""


def test_a_call_still_holds_its_object_after_an_iterator_over_it_is_closed_inside(tmp_path: Path) -> None:
    got, want = both(tmp_path, CLOSED, CLOSED_INSIDE)
    assert got == want
