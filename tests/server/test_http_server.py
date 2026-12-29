import os
import re
import socket
import sys
from pathlib import Path

import pytest
from support.native import write_files
from support.web_client import FAILURES, HOST, STOP_SECONDS, build_native, free_port, read_remaining, start

SERVERS = Path(__file__).parents[1] / "support" / "http_servers"
DATE = re.compile(rb"\r\nDate: [^\r]*")
OLD, NEW = "Wed, 21 Oct 2015 07:28:00 GMT", "Wed, 21 Oct 2037 07:28:00 GMT"

SITE = {"one.txt": "hi\n", "z.tar.gz": "z", "a b/c&d.html": "<p>", "sub/index.html": "<i>in</i>"}


def ask(first: str, *headers: str, body: str = "") -> bytes:
    length = [f"Content-Length: {len(body.encode())}"] if body else []
    return "\r\n".join([first, "Host: localhost", *length, *headers, "", body]).encode()


API = [
    ask("GET /items HTTP/1.1"),
    ask("POST /items HTTP/1.1", body='{"id": "a", "n": [1, 2.5, null]}'),
    ask("POST /items HTTP/1.1", body='{"id": '),
    ask("GET /items?limit=3 HTTP/1.1"),
    ask("DELETE /items/a HTTP/1.1"),
    ask("GET /items HTTP/1.0"),
    ask("GET /headers HTTP/1.1", "X-One: 1", "X-Two: b c", "X-Three: a", " folded"),
    ask("GET /crash HTTP/1.1"),
    ask("GET /n HTTP/1.1", "x-two: z"),
    ask("GET /who HTTP/1.1", "Content-Type: Text/HTML; charset=utf-8"),
    ask("GET /none HTTP/1.1"),
    ask("PATCH /<b> HTTP/1.1"),
    ask("GET //double HTTP/1.1"),
    b"GET /who\r\n\r\n",
    b"GET\r\n\r\n",
    b"GET /who HTTP/9\r\n\r\n",
    b"GET /who HTTP/2.0\r\n\r\n",
    b"GET /who HTTP/1.\xb2\r\n\r\n",
    b"GET /who HTTP/\xb9.1\r\n\r\n",
    b"GET /who HTTP/1.0\r\nbad line\r\nY: 1\r\n\r\n",
    b"GET /" + b"a" * 70000 + b" HTTP/1.1\r\n\r\n",
    b"GET /who HTTP/1.1\r\n" + b"X: 1\r\n" * 120 + b"\r\n",
    b"",
]
FILES = [
    *(
        ask(f"GET {path} HTTP/1.1", "Connection: close")
        for path in (
            "/",
            "/?q=<1>",
            "/sub",
            "/sub/",
            "/a%20b/",
            "/a%20b/c%26d.html",
            "/one.txt",
            "/z.tar.gz",
            "/one.txt/",
        )
    ),
    ask("GET /../one.txt HTTP/1.0"),
    ask("HEAD /one.txt HTTP/1.0"),
    ask("HEAD /missing HTTP/1.0"),
    ask("GET /one.txt HTTP/1.0", f"If-Modified-Since: {NEW}"),
    ask("GET /one.txt HTTP/1.0", f"If-Modified-Since: {OLD}"),
    ask("POST /p HTTP/1.1", body="héllo") + ask("PUT /q HTTP/1.1", body="bye"),
    ask("DELETE /p HTTP/1.0"),
    ask("POST /p HTTP/1.1", "Expect: 100-continue", "Connection: close", body="abc"),
]


RAISED = "Traceback"


def tracebacks(log: str) -> list[tuple[str, str]]:
    calls = [part.splitlines() for part in log.split(RAISED)[1:]]
    own = [[line.partition("http_servers")[2] for line in lines if "http_servers" in line] for lines in calls]
    return [(places[-1], lines[lines.index("-" * 40) - 1]) for places, lines in zip(own, calls, strict=True)]


def site(folder: Path) -> Path:
    write_files(folder, SITE)
    for name in SITE:
        os.utime(folder / name, (1700000000, 1700000000))
    (folder / "sub" / "deep").mkdir()
    (folder / "link").symlink_to("one.txt")
    return folder


def answer(port: int, request: bytes) -> bytes:
    with socket.create_connection((HOST, port), timeout=STOP_SECONDS) as connection:
        connection.sendall(request)
        connection.shutdown(socket.SHUT_WR)
        return DATE.sub(b"", read_remaining(connection)).replace(str(port).encode(), b"PORT")


@pytest.mark.parametrize(("name", "requests"), [("api", API), ("files", FILES)])
def test_a_server_answers_as_in_cpython(tmp_path: Path, name: str, requests: list[bytes]) -> None:
    program, folder = SERVERS / f"{name}.py", site(tmp_path / "site")
    found, raised = [], []
    for i, command in enumerate(([str(build_native(program, tmp_path))], [sys.executable, str(program)])):
        port = free_port()
        server = start([*command, str(port), str(folder)], port, tmp_path / f"{i}.log")
        answers = [answer(port, request) for request in requests]
        code, log = server.stop()
        assert not any(failure in log for failure in FAILURES if failure != RAISED), log
        raised.append(tracebacks(log))
        found.append((answers, code, [line for line in log.splitlines() if line.startswith(">")]))
    assert raised[0] == raised[1]
    for request, got, wanted in zip(requests, found[0][0], found[1][0], strict=True):
        assert got == wanted, request[:200]
    assert found[0][1:] == found[1][1:]
