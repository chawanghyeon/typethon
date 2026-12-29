import contextlib
import gzip
import socket
import socketserver
import threading
import zlib
from collections.abc import Iterator
from pathlib import Path
from typing import ClassVar

import pytest
from fuzz.inputs import damaged_bytes
from support.native import build_program, run_binary
from support.web_client import HOST, Server, build_native, failures, start_fastapi, start_native

COUNT = 1500
ANSWER_COUNT = 1200
SECONDS = 10
SERVED = """
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from fastapi import Cookie, FastAPI, File, Form, Header, Request, UploadFile, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, EmailStr, Field, HttpUrl

app = FastAPI()


class Part(BaseModel):
    name: str = Field(min_length=1, pattern="^[a-z]+$")
    size: float | None = None


class Order(BaseModel):
    id: UUID
    when: datetime
    price: Decimal
    mail: EmailStr
    link: HttpUrl
    parts: list[Part] = []
    notes: dict[str, int | str] = {}


@app.post("/orders")
def order(given: Order) -> Order:
    return given


@app.post("/forms")
async def form(name: str = Form(), count: int = Form(1), data: UploadFile = File()) -> dict[str, str | int]:
    held = await data.read()
    return {"name": name, "count": count, "file": data.filename or "", "size": len(held)}


@app.get("/items/{number}")
def item(
    number: int,
    day: date | None = None,
    tag: str = "",
    x_token: str = Header(""),
    session: str = Cookie(""),
) -> dict[str, str | int]:
    return {"number": number, "day": str(day), "tag": tag, "token": x_token, "session": session}


@app.post("/raw")
async def raw(request: Request) -> dict[str, int]:
    return {"size": len(await request.body()), "headers": len(request.headers)}


@app.websocket("/echo")
async def echo(socket: WebSocket) -> None:
    await socket.accept()
    try:
        while True:
            await socket.send_text(await socket.receive_text())
    except WebSocketDisconnect:
        return
"""
BODY = (
    b'{"id": "12345678-1234-5678-1234-567812345678", "when": "2024-02-29T23:59:59Z", "price": "1.50", "mail": "a@b.co",'
    b' "link": "http://a.b/c?d#e", "parts": [{"name": "ab", "size": 1e3}], "notes": {"a": 1, "b": "x"}}'
)
PARTS = (
    b'--xx\r\nContent-Disposition: form-data; name="name"\r\n\r\nab\r\n'
    b'--xx\r\nContent-Disposition: form-data; name="data"; filename="a.txt"\r\n'
    b"Content-Type: text/plain\r\n\r\nhello\r\n"
    b"--xx--\r\n"
)
FRAME_PARTS = ((b"\x81\x82", b"`b"), (b"\x01\x82", b"`b"), (b"\x80\x80", b""), (b"\x89\x80", b""), (b"\x88\x80", b""))
MASK = b"\x01\x02\x03\x04"
FRAMES = b"".join(start + MASK + rest for start, rest in FRAME_PARTS)


def posted(path: bytes, kind: bytes, body: bytes) -> bytes:
    head = b"POST %s HTTP/1.1\r\nHost: a\r\nContent-Type: %s\r\nContent-Length: %d\r\n\r\n"
    return head % (path, kind, len(body)) + body


REQUESTS = (
    posted(b"/orders", b"application/json", BODY),
    posted(b"/forms", b"multipart/form-data; boundary=xx", PARTS),
    posted(b"/raw", b"text/plain; charset=utf-8", b"abc") + b"GET /items/1 HTTP/1.1\r\nHost: a\r\n\r\n",
    b"POST /raw HTTP/1.1\r\nHost: a\r\nTransfer-Encoding: chunked\r\n\r\n"
    b"3\r\nabc\r\nA;x=y\r\n0123456789\r\n0\r\nT: x\r\n\r\n",
    b"GET /items/12?day=2024-02-29&tag=%EA%B0%80+b HTTP/1.1\r\nHost: a\r\nX-Token: t\r\nCookie: session=a; b=c\r\n\r\n",
    b"GET /echo HTTP/1.1\r\nHost: a\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\n"
    b"Sec-WebSocket-Key: dHlwZXRob24tc29ja2V0IQ==\r\n\r\n" + FRAMES,
)


def answered(port: int, request: bytes) -> bytes:
    found = b""
    with socket.create_connection((HOST, port), timeout=SECONDS) as wire:
        try:
            wire.sendall(request)
            wire.shutdown(socket.SHUT_WR)
            while piece := wire.recv(65536):
                found += piece
        except (BrokenPipeError, ConnectionResetError):
            pass
    return found


@pytest.fixture(scope="module")
def served(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Server]:
    folder = tmp_path_factory.mktemp("damaged")
    program = folder / "served.py"
    program.write_text(SERVED)
    server = start_native(build_native(program, folder), folder / "log.txt")
    yield server
    server.stop()


def refused_by_fastapi(folder: Path, requests: list[bytes]) -> list[bytes]:
    program = folder / "served.py"
    program.write_text(SERVED)
    server = start_fastapi(program, folder / "fastapi.txt")
    try:
        return [request for request in requests if answered(server.port, request).startswith(b"HTTP/1.1 500")]
    finally:
        server.stop()


def test_damaged_requests_are_answered_or_refused_and_leave_the_server_clean(served: Server, tmp_path: Path) -> None:
    good = [answered(served.port, request).partition(b"\r\n")[0] for request in REQUESTS]
    assert good == [b"HTTP/1.1 200 OK"] * 5 + [b"HTTP/1.1 101 Switching Protocols"]
    given = damaged_bytes(0, COUNT, REQUESTS)
    broken = [request for request in given if answered(served.port, request).startswith(b"HTTP/1.1 500")]
    assert broken == refused_by_fastapi(tmp_path, broken)
    assert answered(served.port, REQUESTS[0]).startswith(b"HTTP/1.1 200")
    code, log = served.stop()
    assert (code, failures(log)) == (0, [])


ASKING = """
import http.client
import sys
import urllib.request

import httpx
import requests

URL = f"http://127.0.0.1:{sys.argv[1]}/"


def ask(kind: int) -> str:
    if kind == 0:
        with urllib.request.urlopen(URL, timeout=5) as r:
            return f"{r.status} {len(r.read())} {len(list(r.headers.items()))}"
    if kind == 1:
        got = requests.get(URL, timeout=5)
        return f"{got.status_code} {len(got.text)} {got.encoding} {len(list(got.cookies))}"
    if kind == 2:
        answer = httpx.get(URL, timeout=5, follow_redirects=True)
        return f"{answer.status_code} {len(answer.text)} {len(list(answer.cookies))}"
    line = http.client.HTTPConnection("127.0.0.1", int(sys.argv[1]), timeout=5)
    line.request("GET", "/")
    held = line.getresponse()
    return f"{held.status} {held.reason} {len(held.read())}"


def main() -> None:
    for i in range(int(sys.argv[2])):
        try:
            print(i, ascii(ask(i % 4)))
        except Exception as e:
            print(i, type(e).__name__)


if __name__ == "__main__":
    main()
"""
ANSWERS = (
    b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\nContent-Type: text/plain; charset=latin-1\r\n\r\nhello",
    b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n3\r\nabc\r\nA;x=y\r\n0123456789\r\n0\r\nT: x\r\n\r\n",
    b"HTTP/1.0 404 Not Found\r\nSet-Cookie: a=b; Max-Age=60; Path=/; Expires=Thu, 01 Jan 2099 00:00:00 GMT\r\n\r\nx",
    b"HTTP/1.1 100 Continue\r\n\r\nHTTP/1.1 200 OK\r\nContent-Encoding: gzip\r\nConnection: close\r\n\r\n"
    + gzip.compress(b"hello " * 20, mtime=0),
    b"HTTP/1.1 200 OK\r\nContent-Encoding: deflate\r\nVary: a\r\n folded\r\nVary: b\r\n\r\n"
    + zlib.compress(b"ab" * 30),
)


class Answering(socketserver.BaseRequestHandler):
    given: ClassVar[Iterator[bytes]]

    def handle(self) -> None:
        self.request.settimeout(SECONDS)
        with contextlib.suppress(OSError):
            self.request.recv(65536)
            self.request.sendall(next(self.given, b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n"))


def test_damaged_answers_raise_or_are_read_and_leave_the_client_clean(tmp_path: Path) -> None:
    Answering.given = iter(damaged_bytes(1, 2 * ANSWER_COUNT, ANSWERS))
    with socketserver.TCPServer((HOST, 0), Answering) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        exe = build_program(ASKING, tmp_path)
        done = run_binary(exe, str(server.server_address[1]), str(ANSWER_COUNT))
        server.shutdown()
    assert (done.returncode, done.stderr, done.stdout.count("\n")) == (0, "", ANSWER_COUNT)
    assert "'200 " in done.stdout
