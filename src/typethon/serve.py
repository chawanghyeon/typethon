import os
import signal
import subprocess
import sys
import tempfile
import threading
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from types import FrameType

Handler = Callable[[int, FrameType | None], object] | int | signal.Handlers | None
POLL_SECONDS = 0.25
STOP_SECONDS = 10


def say(level: str, text: str) -> None:
    print(f"{level}:{' ' * (9 - len(level))}{text}", file=sys.stderr)


@contextmanager
def handling(handlers: dict[int, Handler]) -> Generator[None]:
    kept = {number: signal.getsignal(number) for number in handlers}
    for number, handler in handlers.items():
        signal.signal(number, handler)
    try:
        yield
    finally:
        for number, old in kept.items():
            signal.signal(number, old if old is not None else signal.SIG_DFL)


def run_server(exe: Path, arguments: list[str]) -> int:
    child = subprocess.Popen([str(exe), *arguments])
    with handling({signal.SIGINT: signal.SIG_IGN, signal.SIGTERM: lambda n, frame: child.send_signal(signal.SIGTERM)}):
        return child.wait()


def stop(child: subprocess.Popen[bytes] | None) -> None:
    if child is None or child.poll() is not None:
        return
    child.terminate()
    try:
        child.wait(timeout=STOP_SECONDS)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait()


def mtime(path: Path) -> int:
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return 0


def stamps(root: Path) -> dict[str, int]:
    found: dict[str, int] = {}
    for folder, names, files in os.walk(root):
        names[:] = [n for n in names if not n.startswith(".") and n != "__pycache__"]
        found |= {str(Path(folder) / f): mtime(Path(folder) / f) for f in files if f.endswith(".py")}
    return found


def changed(now: dict[str, int], seen: dict[str, int]) -> str:
    return min(path for path in now.keys() | seen.keys() if now.get(path) != seen.get(path))


@dataclass
class Reloader:
    build: Callable[[Path], bool]
    watch: Path
    exe: Path
    arguments: list[str]

    def start(self) -> subprocess.Popen[bytes] | None:
        return subprocess.Popen([str(self.exe), *self.arguments]) if self.build(self.exe) else None

    def run(self) -> int:
        stopped = threading.Event()

        def request_stop(number: int, frame: FrameType | None) -> None:
            stopped.set()

        with handling({signal.SIGINT: request_stop, signal.SIGTERM: request_stop}):
            say("INFO", f"Will watch for changes in these directories: ['{self.watch.resolve()}']")
            say("INFO", f"Started reloader process [{os.getpid()}] using StatReload")
            seen, child = stamps(self.watch), self.start()
            while not stopped.wait(POLL_SECONDS):
                now = stamps(self.watch)
                if now != seen:
                    say("WARNING", f"StatReload detected changes in '{changed(now, seen)}'. Reloading...")
                    stop(child)
                    seen, child = now, self.start()
            stop(child)
        say("INFO", f"Stopping reloader process [{os.getpid()}]")
        return 0


def supervise(build: Callable[[Path], bool], watch: Path | None, arguments: list[str]) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "server"
        if watch is not None:
            return Reloader(build, watch, exe, arguments).run()
        return run_server(exe, arguments) if build(exe) else 1
