from pathlib import Path

import pytest
from support.native import both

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


@pytest.mark.parametrize("caller", [OVERLAPPING, SLOW_OUTPUT, WATCHED])
def test_a_call_waits_for_what_another_thread_holds(tmp_path: Path, caller: str) -> None:
    got, want = both(tmp_path, ACCOUNTS, THREADS + caller)
    assert got == want
