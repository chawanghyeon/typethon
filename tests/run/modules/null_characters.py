import asyncio
import locale
import os
import socket
import sqlite3
import subprocess
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import TypeVar

T = TypeVar("T")
HOST = "127.0.0.1\0x"
PLACE = "a\0b"


def tried(name: str, act: Callable[[], T]) -> None:
    try:
        act()
        print(name, "ran")
    except (TypeError, ValueError, sqlite3.Error) as e:
        print(name, type(e).__name__, e)


def done(name: str, act: Callable[[], None]) -> None:
    try:
        act()
        print(name, "ran")
    except (TypeError, ValueError) as e:
        print(name, type(e).__name__, e)


async def dialed() -> None:
    try:
        await asyncio.open_connection(HOST, 1)
    except ValueError as e:
        print("open_connection", e)


async def served(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    writer.close()


async def listened() -> None:
    try:
        await asyncio.start_server(served, HOST, 0)
    except ValueError as e:
        print("start_server", e)


def sockets() -> None:
    with socket.socket() as s:
        done("connect", lambda: s.connect((HOST, 1)))
        done("bind", lambda: s.bind((HOST, 0)))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        tried("sendto", lambda: s.sendto(b"", (HOST, 1)))
    tried("gethostbyname", lambda: socket.gethostbyname(HOST))
    tried("gethostbyname_ex", lambda: socket.gethostbyname_ex(HOST))
    tried("gethostbyaddr", lambda: socket.gethostbyaddr(HOST))
    tried("server", lambda: HTTPServer((HOST, 0), BaseHTTPRequestHandler))


def databases() -> None:
    tried("sqlite", lambda: sqlite3.connect(PLACE))
    db = sqlite3.connect(":memory:")
    tried("script", lambda: db.executescript("select 1;\0x"))
    tried("query", lambda: db.execute("select 1;\0x"))
    db.close()


def paths() -> None:
    tried("expanduser", lambda: os.path.expanduser("~root\0x/a"))
    tried("path", lambda: Path("~root\0x/a").expanduser())
    tried("listdir", lambda: os.listdir(PLACE))
    done("make", lambda: os.makedirs(PLACE))
    tried("open", lambda: Path(PLACE).read_text())
    print(os.path.exists(PLACE), Path(PLACE).is_file(), os.environ.get(PLACE))


def main() -> None:
    sockets()
    asyncio.run(dialed())
    asyncio.run(listened())
    databases()
    paths()
    tried("setlocale", lambda: locale.setlocale(locale.LC_ALL, "C\0x"))
    tried("run", lambda: subprocess.run(["true", PLACE], check=False))


if __name__ == "__main__":
    main()
