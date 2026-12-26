import http.client
import smtplib
import socket
import sqlite3
import subprocess
import time
import urllib.request
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")
NAN = float("nan")
CASES = (NAN, 1e300, float("inf"), 1e10, -1.0, -1e300)


def tried(name: str, act: Callable[[], T]) -> None:
    try:
        act()
        print(name, "ran")
    except (OverflowError, ValueError) as e:
        print(name, type(e).__name__, e)
    except subprocess.TimeoutExpired:
        print(name, "late")


def slept(seconds: float) -> None:
    try:
        time.sleep(seconds)
    except (OverflowError, ValueError) as e:
        print("sleep", type(e).__name__, e)


def set_on(s: socket.socket, seconds: float) -> None:
    try:
        s.settimeout(seconds)
        socket.setdefaulttimeout(seconds)
    except (OverflowError, ValueError) as e:
        print("settimeout", type(e).__name__, e)


def connected(url: str, port: int, seconds: float) -> None:
    tried("urlopen", lambda: urllib.request.urlopen(url, timeout=seconds))
    tried("create_connection", lambda: socket.create_connection(("127.0.0.1", port), timeout=seconds))
    tried("smtp", lambda: smtplib.SMTP("127.0.0.1", port, timeout=seconds))
    try:
        http.client.HTTPConnection("127.0.0.1", port, timeout=seconds).connect()
    except (OverflowError, ValueError) as e:
        print("http.client", type(e).__name__, e)


def ran(seconds: float) -> None:
    wait = ["sleep", "0.2"]
    tried("capture", lambda: subprocess.run(wait, check=False, capture_output=True, timeout=seconds))
    tried("no input", lambda: subprocess.run(wait, check=False, input=b"", timeout=seconds))
    tried("input", lambda: subprocess.run(wait, check=False, input=b"x", timeout=seconds))
    tried("run", lambda: subprocess.run(wait, check=False, timeout=seconds))


def main() -> None:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        for seconds in CASES:
            print(seconds)
            slept(seconds)
            set_on(listener, seconds)
            connected(f"http://127.0.0.1:{port}/", port, seconds)
            ran(seconds)
        tried("poll", lambda: subprocess.run(["true"], check=False, capture_output=True, timeout=3e6))
    for seconds in CASES:
        db = sqlite3.connect(":memory:", timeout=seconds)
        row: tuple[int] | None = db.execute("PRAGMA busy_timeout").fetchone()
        print(row)


if __name__ == "__main__":
    main()
