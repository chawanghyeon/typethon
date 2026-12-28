from pathlib import Path

from support.native import both
from support.sanitized_module import sanitized_lines

REDIRECTS = """import io
from collections.abc import Callable, Iterator
from contextlib import redirect_stdout


def told(name: str) -> Iterator[str]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        print("in", name)
        yield "open " + name
        print("out", name)
    yield f"{name}: {buf.getvalue()!r}"


def say(text: str) -> None:
    print("say", text)


def captured(f: Callable[[int], int], n: int) -> str:
    buf = io.StringIO()
    with redirect_stdout(buf):
        print("start")
        for i in range(n):
            print("result", f(i))
        say("end")
    return buf.getvalue()


def _tail(buf: io.StringIO, word: str) -> str:
    print(word, end=";")
    return buf.getvalue()


def reads(f: Callable[[int], int]) -> list[str]:
    buf = io.StringIO()
    seen: list[str] = []
    with redirect_stdout(buf):
        for n in range(3):
            if f(n) == 0:
                continue
            seen.append(_tail(buf, f"n{n}"))
        buf.write("direct;")
        print("late")
    seen.append(buf.getvalue())
    return seen
"""

CALLS = """import sys
import threading

import mod

real = sys.stdout
g = mod.told("dropped")
first = next(g)
del g
print(first, sys.stdout is real)
g = mod.told("closed")
first = next(g)
g.close()
print(first, sys.stdout is real)
g = mod.told("elsewhere")
first = next(g)
thread = threading.Thread(target=g.close)
thread.start()
thread.join()
print(first, sys.stdout is real)
a, b = mod.told("a"), mod.told("b")
seen = [next(a), next(b), next(a), next(b)]
sys.stdout = real
print(seen)


def shouts(n):
    print("python", n)
    mod.say(f"module {n}")
    return n * 2


print(repr(mod.captured(shouts, 2)))
print(mod.reads(shouts))
print(repr(mod.captured(lambda n: len(mod.captured(shouts, n)), 2)))


def fails(n):
    raise ValueError("no")


try:
    mod.captured(fails, 1)
except ValueError as e:
    print(e, sys.stdout is real)
del sys.stdout
try:
    mod.captured(shouts, 1)
except AttributeError as e:
    sys.stdout = real
    print(e)
"""


def test_redirect_stdout_in_a_module_takes_what_python_prints_and_ends_where_the_generator_does(tmp_path: Path) -> None:
    got, want = both(tmp_path, REDIRECTS, CALLS)
    assert got == want
    assert sanitized_lines(REDIRECTS, CALLS, tmp_path / "again") == want.splitlines()
