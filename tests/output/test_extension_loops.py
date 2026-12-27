from pathlib import Path

from support.native import both
from support.sanitized_module import sanitized_lines

MODULE = """import asyncio
from collections.abc import Callable

GATE: asyncio.Semaphore = asyncio.Semaphore(2)
STARTED: list[asyncio.Task[int]] = []


async def _named(name: str, wait: float) -> str:
    await asyncio.sleep(wait)
    return name


async def _together(names: list[str], wait: float) -> list[str]:
    return list(await asyncio.gather(*[_named(n, wait) for n in names]))


def together(names: list[str], wait: float) -> list[str]:
    return asyncio.run(_together(names, wait))


async def _gated(n: int) -> int:
    async with GATE:
        await asyncio.sleep(0.001)
        return n


async def _started(n: int) -> int:
    global STARTED
    for i in range(n):
        STARTED.append(asyncio.create_task(_gated(i)))
    await asyncio.sleep(0.05)
    return sum(t.result() for t in STARTED if t.done())


def started(n: int) -> int:
    global STARTED
    STARTED.clear()
    return asyncio.run(_started(n))


async def _fails(kind: str) -> int:
    if kind == "value":
        raise ValueError("bad")
    if kind == "timeout":
        async with asyncio.timeout(0.01):
            await asyncio.sleep(5)
    if kind == "exit":
        raise SystemExit(3)
    if kind == "keyboard":
        raise KeyboardInterrupt
    if kind == "cancelled":
        raise asyncio.CancelledError
    if kind == "refused":
        await asyncio.open_connection("127.0.0.1", 1)
    return 1


def fails(kind: str) -> int:
    return asyncio.run(_fails(kind))


async def _calls(f: Callable[[int], int]) -> int:
    total = 0
    for i in range(3):
        await asyncio.sleep(0)
        total += f(i)
    return total


def calls(f: Callable[[int], int]) -> int:
    return asyncio.run(_calls(f))


async def _child(code: str) -> str:
    p = await asyncio.create_subprocess_exec("/bin/sh", "-c", code, stdout=asyncio.subprocess.PIPE)
    out, _ = await p.communicate()
    return f"{out.decode().strip()} {p.returncode}"


async def _children(n: int, code: str) -> list[str]:
    return list(await asyncio.gather(*[_child(code) for _ in range(n)]))


def children(n: int, code: str) -> list[str]:
    return asyncio.run(_children(n, code))


async def _shout(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    line = await reader.readline()
    writer.write(line.upper())
    await writer.drain()
    writer.close()


async def _said(port: int, text: str) -> str:
    reader, writer = await asyncio.open_connection("localhost", port)
    writer.write(f"{text}\\n".encode())
    line = await reader.readline()
    writer.close()
    return line.decode().strip()


async def _talk(n: int) -> list[str]:
    server = await asyncio.start_server(_shout, "localhost", 0)
    port: int = server.sockets[0].getsockname()[1]
    async with server:
        return list(await asyncio.gather(*[_said(port, f"hi{i}") for i in range(n)]))


def talk(n: int) -> list[str]:
    return asyncio.run(_talk(n))


async def _until(done: Callable[[], bool]) -> bool:
    while not done():
        await asyncio.sleep(0)
    return True


def until(done: Callable[[], bool]) -> bool:
    return asyncio.run(_until(done))
"""
CALLER = """import asyncio
import signal
import threading
import time
import warnings

import mod

warnings.simplefilter("ignore")
signal.signal(signal.SIGINT, signal.default_int_handler)


def tried(call, *args):
    try:
        return call(*args)
    except BaseException as e:
        return f"{type(e).__module__}.{type(e).__name__} {e}"


def threads(call, count, *args):
    got = []
    running = [threading.Thread(target=lambda: got.append(tried(call, *args))) for _ in range(count)]
    begun = time.monotonic()
    for t in running:
        t.start()
    for t in running:
        t.join()
    return got, time.monotonic() - begun


def interrupted(number, seconds):
    main = threading.main_thread().ident
    threading.Timer(0.1, lambda: signal.pthread_kill(main, number)).start()
    begun = time.monotonic()
    return tried(mod.together, ["late"], seconds), time.monotonic() - begun < seconds


async def inside():
    return tried(mod.together, ["x"], 0.0), await asyncio.to_thread(mod.together, ["y"], 0.0)


def refuses(i):
    raise LookupError("from the callback")


def told(number, frame):
    raise RuntimeError("from the handler")


got, took = threads(mod.together, 6, ["a", "b"], 0.3)
print(got, took < 1.5)
print(mod.started(5))
for kind in ("value", "timeout", "exit", "keyboard", "cancelled", "refused", "nothing"):
    print(kind, tried(mod.fails, kind))
print(mod.calls(lambda i: i * 2), tried(mod.calls, refuses))
print(tried(mod.calls, lambda i: asyncio.run(asyncio.sleep(0, 5))))
print(tried(mod.calls, lambda i: len(mod.together(["x"], 0.0))))
print(asyncio._get_running_loop(), asyncio.run(inside()), asyncio._get_running_loop())
print(mod.children(3, "echo hi; exit 4"), threads(mod.children, 3, 2, "echo x")[0])
print(mod.talk(5), threads(mod.talk, 3, 3)[0])
done = []
threading.Timer(0.05, lambda: done.append(1)).start()
print(mod.until(lambda: bool(done)))
print(interrupted(signal.SIGINT, 5.0))
signal.signal(signal.SIGUSR1, told)
print(interrupted(signal.SIGUSR1, 5.0))
print(signal.getsignal(signal.SIGINT) is signal.default_int_handler, signal.getsignal(signal.SIGCHLD).name)
print(signal.set_wakeup_fd(-1))
print(mod.together(["last"], 0.0))
"""
SHARED = """
print(threads(mod.started, 4, 5)[0])
"""


def test_a_module_runs_an_event_loop_as_cpython_does(tmp_path: Path) -> None:
    got, want = both(tmp_path, MODULE, CALLER)
    assert got == want


def test_the_event_loops_of_a_module_are_memory_safe(tmp_path: Path) -> None:
    lines = sanitized_lines(MODULE, CALLER + SHARED, tmp_path)
    assert lines[-2:] == ["['last']", "[10, 10, 10, 10]"]


BESIDE = """
import asyncio


async def _opened(port: int) -> asyncio.StreamWriter:
    _, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(b"open")
    return writer


async def _asked(port: int, i: int) -> str:
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(f"ask {i}\\n".encode())
    line = await reader.readline()
    writer.close()
    return line.decode().strip()


async def _held(port: int, rounds: int) -> int:
    right = 0
    for i in range(rounds):
        for _ in range(3):
            asyncio.create_task(_opened(port))
        await asyncio.sleep(0.003)
        right += int(await asyncio.wait_for(_asked(port, i), 5.0) == f"got ask {i}")
    return right


def hold(port: int, rounds: int) -> int:
    return asyncio.run(_held(port, rounds))


async def _nothing() -> int:
    await asyncio.sleep(0)
    return 1


def nothing() -> int:
    return asyncio.run(_nothing())
"""
BESIDE_CALLER = """
import socketserver
import sys
import threading

import mod


class Echo(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            for line in self.rfile:
                self.wfile.write(b"got " + line)
        except OSError:
            pass


socketserver.ThreadingTCPServer.daemon_threads = True
socketserver.ThreadingTCPServer.request_queue_size = 128
server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Echo)
threading.Thread(target=server.serve_forever, daemon=True).start()
sys.setswitchinterval(0.0001)
done, right = [], []


def spin():
    while not done:
        mod.nothing()


beside = [threading.Thread(target=spin) for _ in range(2)]
holders = [threading.Thread(target=lambda: right.append(mod.hold(server.server_address[1], 10))) for _ in range(3)]
for t in [*beside, *holders]:
    t.start()
for t in holders:
    t.join()
done.append(1)
for t in beside:
    t.join()
print(right)
"""


def test_each_thread_frees_only_the_tasks_of_its_own_loop(tmp_path: Path) -> None:
    assert sanitized_lines(BESIDE, BESIDE_CALLER, tmp_path) == ["[10, 10, 10]"]


ENDED = """__all__ = ["group", "passed", "wait"]

import asyncio
from collections.abc import Callable

from typethon import own


async def rest() -> None:
    await asyncio.sleep(0.01)


async def child(f: own[Callable[[], None]]) -> None:
    await asyncio.sleep(0)
    f()


async def grouped(f: own[Callable[[], None]], inside: bool) -> str:
    try:
        async with asyncio.TaskGroup() as g:
            g.create_task(rest())
            if inside:
                f()
            else:
                g.create_task(child(f))
    except ExceptionGroup as e:
        return f"group {e.message} {len(e.exceptions)}"
    except BaseExceptionGroup as e:
        return f"base group {e.message} {len(e.exceptions)}"
    except BaseException as e:
        return f"bare {type(e).__name__}"
    return "none"


async def awaited(f: own[Callable[[], None]]) -> str:
    try:
        await asyncio.create_task(child(f))
    except asyncio.CancelledError as e:
        return f"cancelled {e!r} {e.args}"
    except BaseException as e:
        return f"caught {e}"
    return "none"


async def through(f: own[Callable[[], None]]) -> None:
    await child(f)


def group(f: own[Callable[[], None]], inside: bool) -> str:
    return asyncio.run(grouped(f, inside))


def wait(f: own[Callable[[], None]]) -> str:
    return asyncio.run(awaited(f))


def passed(f: own[Callable[[], None]]) -> None:
    asyncio.run(through(f))
"""
ENDED_CALLER = """import asyncio

import mod


class Stop(BaseException):
    pass


class Mine(ValueError):
    pass


def raiser(e):
    def f():
        raise e
    return f


RAISED = [Stop("s"), GeneratorExit("g"), Mine(1, 2), SystemExit(3), KeyboardInterrupt("k")]
CALLS = {
    "in": lambda f: mod.group(f, True),
    "child": lambda f: mod.group(f, False),
    "wait": mod.wait,
    "passed": mod.passed,
}
for e in [*RAISED, asyncio.CancelledError("cx"), asyncio.CancelledError()]:
    for name, call in CALLS.items():
        try:
            print(repr(e), name, call(raiser(e)))
        except BaseException as x:
            print(repr(e), name, "raised", repr(x), x is e, x.args)
"""


def test_a_task_group_and_a_task_give_back_any_exception_that_a_callable_raised(tmp_path: Path) -> None:
    got, want = both(tmp_path, ENDED, ENDED_CALLER)
    assert got == want
