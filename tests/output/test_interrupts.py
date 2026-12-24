import signal
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest
from support.native import build_program

PROGRAM = """import asyncio
import subprocess
import sys
import time

import requests


async def waits() -> None:
    try:
        await asyncio.sleep(20)
    finally:
        print("left")


def run(kind: str) -> None:
    if kind == "sleep":
        time.sleep(20)
    elif kind == "input":
        print(input())
    elif kind == "lines":
        for line in sys.stdin:
            print(line)
    elif kind == "while":
        n = 0
        while True:
            n += 1
    elif kind == "for":
        total = 0
        for i in range(10**15):
            total += i
        print(total)
    elif kind == "child":
        subprocess.run(["sleep", "20"], check=False)
    elif kind == "captured":
        subprocess.run(["sleep", "20"], check=False, capture_output=True)
    elif kind == "timed":
        subprocess.run(["sleep", "20"], check=False, timeout=30.0)
    elif kind == "asyncio":
        asyncio.run(waits())
    elif kind.startswith("http"):
        print(requests.get(kind, timeout=20.0).text)


def main() -> None:
    kind = sys.argv[1]
    print("ready", flush=True)
    try:
        run(kind.removeprefix("uncaught-"))
    except KeyboardInterrupt:
        print("bye")
        if kind.startswith("uncaught-"):
            raise
    finally:
        print("cleaned")


if __name__ == "__main__":
    main()
"""
WAITS = ("sleep", "input", "lines", "while", "for", "child", "captured", "timed", "asyncio")
KINDS = (*WAITS, "uncaught-sleep", "uncaught-asyncio")


class Slow(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        time.sleep(3)

    def log_message(self, format: str, *args: object) -> None:
        return


@pytest.fixture(scope="module")
def commands(tmp_path_factory: pytest.TempPathFactory) -> tuple[list[str], list[str]]:
    folder = tmp_path_factory.mktemp("interrupts")
    source = folder / "program.py"
    source.write_text(PROGRAM)
    return [str(build_program(PROGRAM, folder, "program"))], [sys.executable, str(source)]


def interrupted(command: list[str], kind: str) -> tuple[str, int]:
    pipe = subprocess.PIPE
    with subprocess.Popen([*command, kind], stdin=pipe, stdout=pipe, stderr=pipe, text=True) as child:
        assert child.stdout is not None
        assert child.stdout.readline() == "ready\n"
        time.sleep(0.3)
        child.send_signal(signal.SIGINT)
        out, _ = child.communicate(timeout=15)
        return out, child.returncode


@pytest.mark.parametrize("kind", KINDS)
def test_ctrl_c_raises_where_the_program_waits(commands: tuple[list[str], list[str]], kind: str) -> None:
    native, python = commands
    assert interrupted(native, kind) == interrupted(python, kind)


def test_ctrl_c_ends_a_request(commands: tuple[list[str], list[str]]) -> None:
    with HTTPServer(("127.0.0.1", 0), Slow) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/"
        assert interrupted(commands[0], url) == ("bye\ncleaned\n", 0)
        server.shutdown()
