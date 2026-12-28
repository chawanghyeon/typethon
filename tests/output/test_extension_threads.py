from pathlib import Path

from support.native import both, module_output
from support.sanitized_module import sanitized_lines

MODULE = """import json
import os
import socket
import subprocess
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from pydantic import BaseModel, field_validator

from typethon import inout

seen: list[str] = []


class Counter:
    def __init__(self, start: int) -> None:
        self.n: int = start

    def slow(self, by: int, wait: float) -> int:
        time.sleep(wait)
        return self.n + by

    def add(self: inout["Counter"], by: int, wait: float) -> int:
        before = self.n
        time.sleep(wait)
        self.n = before + by
        return self.n


class Reply(BaseModel):
    name: str
    size: int

    @field_validator("size")
    @classmethod
    def slowly(cls, value: int) -> int:
        time.sleep(0.01)
        return value


def nap(seconds: float) -> None:
    time.sleep(seconds)


def note(name: str, seconds: float) -> int:
    global seen
    seen.append(name + "<")
    time.sleep(seconds)
    seen.append(name + ">")
    return len(seen)


def notes() -> list[str]:
    return seen.copy()


def shell(command: str) -> str:
    return subprocess.run(["sh", "-c", command], capture_output=True, text=True, check=True).stdout


def failing(command: str) -> str:
    try:
        subprocess.run(["sh", "-c", command], capture_output=True, text=True, check=True)
    except subprocess.CalledProcessError as e:
        time.sleep(0.05)
        raise ValueError(f"{e.returncode}") from e
    return ""


def read_pipe(fd: int, n: int) -> bytes:
    return os.read(fd, n)


def write_pipe(path: str, text: str, times: int) -> int:
    with open(path, "w") as f:
        for _ in range(times):
            f.write(text)
    return times


def read_all(path: str) -> int:
    with open(path) as f:
        return len(f.read())


def answer(port: int, text: str) -> str:
    with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
        s.sendall(text.encode())
        return s.recv(100).decode()


def caught(name: str, seconds: float) -> str:
    try:
        raise KeyError(name)
    except KeyError as first:
        time.sleep(seconds)
        try:
            raise ValueError(name)
        except ValueError as second:
            time.sleep(seconds)
            return f"{first} {second} {second.__context__!r}"


def within(call: Callable[[], None]) -> None:
    try:
        raise KeyError("outer")
    except KeyError:
        call()


def fails() -> None:
    raise ValueError("inner")


def ticks(n: int, seconds: float) -> Iterator[int]:
    for i in range(n):
        time.sleep(seconds)
        yield i


def loaded(path: str) -> Any:  # noqa: ANN401
    return json.loads(Path(path).read_text())


def checked(n: int) -> str:
    replies = [Reply(name=f"r{n}", size=i) for i in range(3)]
    read = Reply.model_validate_json(replies[0].model_dump_json())
    return json.dumps([r.model_dump() for r in replies]) + read.name


def names(path: str) -> list[str]:
    return sorted(entry.name for entry in os.scandir(path) if entry.is_file() and entry.stat().st_size > 0)


def asks(counter: inout[Counter], call: Callable[[], None]) -> None:
    counter.n += 1
    call()


def rests(counter: Counter) -> Iterator[int]:
    yield counter.n
    time.sleep(0.01)
    yield counter.n


def closes(wait: float) -> str:
    s = socket.create_server(("127.0.0.1", 0))
    s.settimeout(wait)
    try:
        s.accept()
    except TimeoutError as e:
        return str(e)
    finally:
        s.close()
    return ""


def nap_and_say(seconds: float) -> None:
    try:
        time.sleep(seconds)
    finally:
        print("woken")
"""
WAITS = """import os, signal, socket, tempfile, threading, time
import mod


def started(f, *args):
    done = []

    def run():
        try:
            done.append(f(*args))
        except Exception as e:
            done.append(repr(e))

    thread = threading.Thread(target=run)
    thread.start()
    return thread, done


def together(calls):
    running = [started(f, *args) for f, *args in calls]
    for thread, _ in running:
        thread.join()
    return [done[0] for _, done in running]


def during(f, *args):
    thread, done = started(f, *args)
    turns = 0
    while thread.is_alive():
        turns += 1
        time.sleep(0.005)
    return done[0], turns > 5


print(during(mod.nap, 0.2))
print(during(mod.shell, "sleep 0.2; echo hi"))
print(during(mod.failing, "sleep 0.1; exit 3"))
print(during(mod.closes, 0.2))
r, w = os.pipe()
threading.Timer(0.2, os.write, (w, b"late")).start()
print(during(mod.read_pipe, r, 10))
with tempfile.TemporaryDirectory() as folder:
    path = os.path.join(folder, "fifo")
    os.mkfifo(path)
    reader = started(lambda: len(open(path).read()))
    print(during(mod.write_pipe, path, "x" * 100, 5000)[0])
    reader[0].join()
    print(reader[1])
    writer = started(lambda: (time.sleep(0.2), open(path, "w").write("y" * 300000))[1])
    print(during(mod.read_all, path), writer[1])
    os.unlink(path)
    for i in range(20):
        open(os.path.join(folder, f"f{i}"), "w").write("[1, 2]" * (i % 2))
    print(len(set(map(str, together([(mod.names, folder)] * 6)))), mod.names(folder))
    print(together([(mod.loaded, os.path.join(folder, "f1"))] * 6))
with socket.create_server(("127.0.0.1", 0)) as server:

    def serve():
        with server.accept()[0] as c:
            data = c.recv(100)
            time.sleep(0.2)
            c.sendall(data.upper())

    serving = started(serve)
    print(during(mod.answer, server.getsockname()[1], "hello"))
    serving[0].join()
"""
STATE = """import os, signal, socket, tempfile, threading, time
import mod


def started(f, *args):
    done = []

    def run():
        try:
            done.append(f(*args))
        except Exception as e:
            done.append(repr(e))

    thread = threading.Thread(target=run)
    thread.start()
    return thread, done


def together(calls):
    running = [started(f, *args) for f, *args in calls]
    for thread, _ in running:
        thread.join()
    return [done[0] for _, done in running]


print(*together([(mod.caught, f"k{i}", 0.01 * (i % 3)) for i in range(12)]), sep="\\n")
print(*together([(mod.checked, i) for i in range(6)]), sep="\\n")
print(*together([(mod.shell, f"sleep 0.0{i}; echo {i}") for i in range(6)]))
print(*together([(mod.failing, f"sleep 0.0{i}; exit {i + 1}") for i in range(6)]))
print(together([(list, mod.ticks(5, 0.01)) for _ in range(4)]))
steps = mod.ticks(3, 0.1)
print(sorted(map(str, together([(next, steps), (next, steps)]))))
shared = mod.Counter(0)
print(together([(shared.slow, i, 0.05) for i in range(6)]))


def callback():
    try:
        mod.fails()
    except ValueError as e:
        print(repr(e.__context__))


mod.within(callback)
try:
    mod.within(mod.fails)
except ValueError as e:
    print(repr(e.__context__))
"""
TURNS = """import os, signal, socket, tempfile, threading, time
import mod


def started(f, *args):
    done = []

    def run():
        try:
            done.append(f(*args))
        except Exception as e:
            done.append(repr(e))

    thread = threading.Thread(target=run)
    thread.start()
    return thread, done


def together(calls):
    running = [started(f, *args) for f, *args in calls]
    for thread, _ in running:
        thread.join()
    return [done[0] for _, done in running]


changed = mod.Counter(0)
print(sorted(together([(changed.add, 1, 0.02) for _ in range(6)])), changed.n)
print(sorted(together([(mod.note, str(i), 0.01) for i in range(6)])), len(mod.notes()))
print(together([(changed.add, 1, 0.1), (changed.slow, 0, 0.0), (getattr, changed, "n")]), changed.n)
mod.asks(changed, lambda: print(together([(changed.slow, 0, 0.0)])))
held = mod.rests(changed)
print(next(held), together([(changed.add, 1, 0.0)]))
print(next(held), next(held, None), changed.add(1, 0.0))
"""
TURNED = [
    "[1, 2, 3, 4, 5, 6] 6",
    "[2, 4, 6, 8, 10, 12] 12",
    "[7, 7, 7] 7",
    """["RuntimeError('Already mutably borrowed')"]""",
    """8 ["RuntimeError('Already borrowed')"]""",
    "8 None 9",
]
SIGNALS = """import os, signal, threading, time
import mod

hits = []


def heard(number, frame):
    hits.append(number)
    if len(hits) == 2:
        raise TimeoutError("late")


signal.signal(signal.SIGALRM, heard)


def tried(f, *args):
    hits.clear()
    for expected in (1, 2):
        signal.setitimer(signal.ITIMER_REAL, 0.1)
        begun = time.monotonic()
        try:
            print(f(*args), end=" ")
        except TimeoutError as e:
            print(repr(e), end=" ")
        while len(hits) < expected:
            time.sleep(0.01)
        print(len(hits), time.monotonic() - begun < 2)


tried(mod.nap, 0.3)
tried(mod.nap_and_say, 0.3)
tried(mod.shell, "sleep 0.3; echo hi")
r, w = os.pipe()
threading.Timer(0.3, os.write, (w, b"x")).start()
tried(mod.read_pipe, r, 10)
"""
CHAIN = """from collections.abc import Callable, Iterator

from typethon import own


class Node:
    def __init__(self, call: own[Callable[[], int]]) -> None:
        self.call: Callable[[], int] = call

    def ask(self) -> int:
        return self.call()


def steps(call: Callable[[], int]) -> Iterator[int]:
    yield 1
    yield call()
"""
CHAINED = """import mod

last = None
for _ in range(100000):
    last = mod.Node(lambda last=last: 1)
print(last.ask())
last = None
for _ in range(50000):
    last = mod.steps(lambda last=last: 1)
    next(last)
last = None
print("gone")
"""


def test_another_thread_goes_on_while_a_call_waits(tmp_path: Path) -> None:
    got, want = both(tmp_path, MODULE, WAITS)
    assert got == want


def test_each_thread_keeps_its_own_exceptions_and_results(tmp_path: Path) -> None:
    got, want = both(tmp_path, MODULE, STATE)
    assert got == want
    assert sanitized_lines(MODULE, STATE, tmp_path / "address") == want.splitlines()


def test_a_call_waits_for_the_one_that_changes_its_object(tmp_path: Path) -> None:
    assert module_output(MODULE, TURNS, tmp_path).splitlines() == TURNED


def test_a_signal_is_heard_while_a_call_waits(tmp_path: Path) -> None:
    got, want = both(tmp_path, MODULE, SIGNALS)
    assert got == want


def test_a_long_chain_through_python_ends(tmp_path: Path) -> None:
    got, want = both(tmp_path, CHAIN, CHAINED)
    assert got == want


CROSSING = """from dataclasses import dataclass
from uuid import UUID

from typethon import inout


@dataclass
class Job:
    id: UUID
    done: int = 0


class Box:
    def __init__(self) -> None:
        self.count: int = 0

    def take(self: inout["Box"], ids: list[UUID]) -> str:
        self.count += len(ids)
        return f"take {self.count}"

    def holds(self, ids: list[UUID]) -> str:
        return f"holds {self.count >= 0 and len(ids) > 0}"
"""
CROSSED = """import threading, time, uuid
import mod


class Slow(uuid.UUID):
    @property
    def bytes(self):
        time.sleep(0.1)
        return uuid.UUID(int=self.int).bytes


def together(*calls):
    done = []

    def run(f, args):
        try:
            done.append(str(f(*args)))
        except RuntimeError as e:
            done.append(repr(e))

    threads = [threading.Thread(target=run, args=(f, args)) for f, *args in calls]
    for thread in threads:
        thread.start()
        time.sleep(0.02)
    for thread in threads:
        thread.join()
    return sorted(done)


box, ids = mod.Box(), [Slow(int=5)]
print(together((box.take, ids), (box.take, ids), (box.holds, ids), (box.take, ids)), box.count)
job, made = mod.Job(uuid.UUID(int=10)), uuid.UUID.__init__


def slowly(self, *args, **kw):
    time.sleep(0.1)
    made(self, *args, **kw)


uuid.UUID.__init__ = slowly
print(together((getattr, job, "id"), (setattr, job, "done", 3), (getattr, job, "id")))
uuid.UUID.__init__ = made
print(job.done)
"""


def test_a_call_waits_while_python_makes_or_reads_a_value(tmp_path: Path) -> None:
    got, want = both(tmp_path, CROSSING, CROSSED)
    assert got == want
