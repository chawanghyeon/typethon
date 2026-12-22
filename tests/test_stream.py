import json
import socket
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from web_client import (
    HOST,
    Server,
    build_native,
    failures,
    missing_modules,
    needs,
    read_remaining,
    start_fastapi,
    start_native,
)

PROGRAM = Path(__file__).parent / "web" / "streaming_raw.py"
GET = b"GET %s HTTP/%s\r\nHost: x\r\n\r\n"
END = b"0\r\n\r\n"


@pytest.fixture(scope="module")
def native(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Server]:
    folder = tmp_path_factory.mktemp("stream")
    server = start_native(build_native(PROGRAM, folder), folder / "native.log")
    yield server
    code, log = server.stop()
    assert (code, failures(log)) == (0, [])


@pytest.fixture(scope="module")
def reference(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Server]:
    needs(missing_modules(PROGRAM.read_text()))
    folder = tmp_path_factory.mktemp("uvicorn")
    server = start_fastapi(PROGRAM, folder / "fastapi.log")
    yield server
    server.stop()


def connect(port: int) -> socket.socket:
    return socket.create_connection((HOST, port), timeout=10)


def asked(port: int, path: bytes, version: bytes = b"1.1") -> socket.socket:
    sock = connect(port)
    sock.sendall(GET % (path, version))
    return sock


def read_until(sock: socket.socket, mark: bytes) -> bytes:
    data = b""
    while mark not in data:
        part = sock.recv(65536)
        if not part:
            return data
        data += part
    return data


def stripped(raw: bytes) -> bytes:
    lines = raw.split(b"\r\n")
    return b"\r\n".join(line for line in lines if not line.startswith((b"date:", b"server:")))


def body_of(raw: bytes) -> bytes:
    return raw.partition(b"\r\n\r\n")[2]


def listed(port: int, path: bytes) -> object:
    with connect(port) as sock:
        sock.sendall(GET % (path, b"1.0"))
        return json.loads(body_of(read_remaining(sock)))


def test_the_first_chunk_arrives_before_the_generator_goes_on(native: Server) -> None:
    with asked(native.port, b"/ticks/3") as sock:
        seen = read_until(sock, b"tick 0\n\r\n")
        assert b"Transfer-Encoding: chunked" in seen and seen.endswith(b"7\r\ntick 0\n\r\n")
        seen_events = listed(native.port, b"/events")
        assert isinstance(seen_events, list) and seen_events[-1] == "tick 0"
        assert read_until(sock, END).endswith(b"7\r\ntick 2\n\r\n" + END)


def wire(server: Server, version: bytes) -> bytes:
    with asked(server.port, b"/ticks/2", version) as sock:
        return stripped(read_remaining(sock) if version == b"1.0" else read_until(sock, END))


@pytest.mark.parametrize("version", [b"1.1", b"1.0"])
def test_the_bytes_on_the_wire_are_the_bytes_uvicorn_sends(native: Server, reference: Server, version: bytes) -> None:
    got = wire(native, version)
    assert got == wire(reference, version)
    assert (b"Transfer-Encoding" in got) == (version == b"1.1")


def test_a_client_that_leaves_makes_the_generator_run_its_finally(native: Server) -> None:
    sock = asked(native.port, b"/ticks/50")
    read_until(sock, b"tick 0\n\r\n")
    sock.close()
    time.sleep(0.8)
    seen = listed(native.port, b"/events")
    assert isinstance(seen, list) and seen[-1] == "closed" and len(seen) < 50


def test_a_slow_reader_holds_the_generator_back(native: Server) -> None:
    sock = connect(native.port)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
    sock.sendall(GET % (b"/endless", b"1.1"))
    time.sleep(0.6)
    first = listed(native.port, b"/flow")
    time.sleep(0.6)
    second = listed(native.port, b"/flow")
    assert isinstance(first, dict) and first == second and first["closed"] == 0
    sock.close()
    time.sleep(0.5)
    final = listed(native.port, b"/flow")
    assert isinstance(final, dict) and final["closed"] == 1


def test_an_exception_in_the_middle_ends_the_connection_without_the_last_chunk(native: Server) -> None:
    with asked(native.port, b"/broken") as sock:
        data = read_remaining(sock)
    assert data.endswith(b"6\r\nfirst\n\r\n") and END not in data


def test_the_connection_serves_the_next_request_after_a_finished_stream(native: Server) -> None:
    with connect(native.port) as sock:
        sock.sendall(GET % (b"/ticks/1", b"1.1"))
        assert read_until(sock, END).endswith(b"tick 0\n\r\n" + END)
        sock.sendall(GET % (b"/flow", b"1.1"))
        assert read_until(sock, b"}").startswith(b"HTTP/1.1 200 OK")
