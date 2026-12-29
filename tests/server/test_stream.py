import contextlib
import json
import re
import signal
import socket
import time
import zlib
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from support.web_client import (
    HOST,
    PONG,
    TEXT,
    Server,
    build_native,
    failures,
    masked_frame,
    missing_modules,
    needs,
    read_frame,
    read_remaining,
    socket_request,
    start_fastapi,
    start_native,
)

PROGRAM = Path(__file__).parents[1] / "web" / "streaming_raw.py"
LAYERED = Path(__file__).parents[1] / "web" / "streaming_raw_layers.py"


YIELDING = Path(__file__).parents[1] / "web" / "streaming_yield.py"
ZIPPED = Path(__file__).parents[1] / "web" / "streaming_gzip_events.py"
HEADERS = Path(__file__).parents[1] / "web" / "headers_cookies.py"
SOCKETS = Path(__file__).parents[1] / "web" / "sockets_echo.py"
LIMITED = Path(__file__).parents[1] / "web" / "docs_request_body_limits.py"
GET = b"GET %s HTTP/%s\r\nHost: x\r\n\r\n"
END = b"0\r\n\r\n"


def native_server(program: Path, folder: Path) -> Iterator[Server]:
    server = start_native(build_native(program, folder), folder / "native.log")
    yield server
    code, log = server.stop()
    assert (code, failures(log)) == (0, [])


@pytest.fixture(scope="module")
def native(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Server]:
    yield from native_server(PROGRAM, tmp_path_factory.mktemp("stream"))


def reference_server(program: Path, folder: Path) -> Iterator[Server]:
    needs(missing_modules(program.read_text()))
    server = start_fastapi(program, folder / "fastapi.log")
    yield server
    server.stop()


@pytest.fixture(scope="module")
def reference(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Server]:
    yield from reference_server(PROGRAM, tmp_path_factory.mktemp("uvicorn"))


@pytest.fixture(scope="module")
def yielding(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Server]:
    yield from native_server(YIELDING, tmp_path_factory.mktemp("yield"))


@pytest.fixture(scope="module")
def yielding_reference(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Server]:
    yield from reference_server(YIELDING, tmp_path_factory.mktemp("yield_uvicorn"))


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


def wire(server: Server, version: bytes, path: bytes = b"/ticks/2") -> bytes:
    with asked(server.port, path, version) as sock:
        return stripped(read_remaining(sock) if version == b"1.0" else read_until(sock, END))


@pytest.mark.parametrize("version", [b"1.1", b"1.0"])
def test_the_bytes_on_the_wire_are_the_bytes_uvicorn_sends(native: Server, reference: Server, version: bytes) -> None:
    got = wire(native, version)
    assert got == wire(reference, version)
    assert (b"Transfer-Encoding" in got) == (version == b"1.1")


def ends_early(port: int, path: bytes, first: bytes, log: bytes) -> bool:
    sock = asked(port, path)
    read_until(sock, first + b"\n\r\n")
    sock.close()
    time.sleep(0.8)
    seen = listed(port, log)
    return isinstance(seen, list) and seen[-1] == "closed" and len(seen) < 50


def test_a_client_that_leaves_makes_the_generator_run_its_finally(native: Server) -> None:
    assert ends_early(native.port, b"/ticks/50", b"tick 0", b"/events")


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


def cut_short(server: Server, path: bytes, last: bytes) -> bool:
    with asked(server.port, path) as sock:
        data = read_remaining(sock)
    return data.endswith(last) and END not in data


def test_an_exception_in_the_middle_ends_the_connection_without_the_last_chunk(native: Server) -> None:
    assert cut_short(native, b"/broken", b"6\r\nfirst\n\r\n")


def test_the_connection_serves_the_next_request_after_a_finished_stream(native: Server) -> None:
    with connect(native.port) as sock:
        sock.sendall(GET % (b"/ticks/1", b"1.1"))
        assert read_until(sock, END).endswith(b"tick 0\n\r\n" + END)
        sock.sendall(GET % (b"/flow", b"1.1"))
        assert read_until(sock, b"}").startswith(b"HTTP/1.1 200 OK")


@pytest.fixture(scope="module")
def layered(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Server]:
    yield from native_server(LAYERED, tmp_path_factory.mktemp("layered"))


@pytest.fixture(scope="module")
def layered_reference(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Server]:
    yield from reference_server(LAYERED, tmp_path_factory.mktemp("layered_uvicorn"))


def test_with_a_middleware_the_first_chunk_arrives_before_the_generator_goes_on(layered: Server) -> None:
    with asked(layered.port, b"/pulses/3") as sock:
        head = read_until(sock, b"pulse 0\n\r\n")
        assert b"x-layer: yes" in head and head.endswith(b"8\r\npulse 0\n\r\n")
        mid = listed(layered.port, b"/seen")
        assert isinstance(mid, list) and mid[-1] == "pulse 0"
        assert read_until(sock, END).endswith(b"8\r\npulse 2\n\r\n" + END)


def test_with_a_middleware_a_client_that_leaves_makes_the_generator_run_its_finally(layered: Server) -> None:
    assert ends_early(layered.port, b"/pulses/50", b"pulse 0", b"/seen")


def test_with_a_middleware_an_exception_in_the_middle_ends_the_connection_without_the_last_chunk(
    layered: Server,
) -> None:
    assert cut_short(layered, b"/cracked", b"5\r\nhead\n\r\n")


def test_with_a_middleware_the_bytes_on_the_wire_are_the_bytes_uvicorn_sends(
    layered: Server, layered_reference: Server
) -> None:
    def pulses_at(server: Server) -> bytes:
        with asked(server.port, b"/pulses/2") as sock:
            return stripped(read_until(sock, END))

    assert pulses_at(layered) == pulses_at(layered_reference)


def test_each_line_of_a_generator_route_arrives_when_it_is_yielded(yielding: Server) -> None:
    with asked(yielding.port, b"/lines/3") as sock:
        seen = read_until(sock, b'{"n":0}\n\r\n')
        assert b"application/jsonl" in seen and b"Transfer-Encoding: chunked" in seen
        logged = listed(yielding.port, b"/log")
        assert isinstance(logged, list) and logged[-1] == "line 0"
        assert read_until(sock, END).endswith(b'8\r\n{"n":2}\n\r\n' + END)


@pytest.mark.parametrize("path", [b"/lines/2", b"/events/2", b"/chunks/2"])
@pytest.mark.parametrize("version", [b"1.1", b"1.0"])
def test_a_generator_route_sends_the_bytes_uvicorn_sends(
    yielding: Server, yielding_reference: Server, path: bytes, version: bytes
) -> None:
    assert wire(yielding, version, path) == wire(yielding_reference, version, path)


def test_a_comment_is_sent_while_the_event_generator_waits(yielding: Server) -> None:
    with asked(yielding.port, b"/idle") as sock:
        data = read_until(sock, END)
    first, ping, last = data.find(b"id: 1"), data.find(b": ping\n\n"), data.find(b"id: 2")
    assert 0 < first < ping < last
    assert data.count(b": ping\n\n") == 2


def test_a_client_that_leaves_cancels_the_generator_route(yielding: Server) -> None:
    sock = asked(yielding.port, b"/lines/50")
    read_until(sock, b'{"n":0}\n\r\n')
    sock.close()
    time.sleep(0.8)
    seen = listed(yielding.port, b"/log")
    assert isinstance(seen, list) and seen[-1] == "closed lines" and len(seen) < 50


def test_an_exception_in_a_generator_route_ends_the_connection_without_the_last_chunk(yielding: Server) -> None:
    assert cut_short(yielding, b"/broken", b"6\r\nfirst\n\r\n")


@pytest.fixture(scope="module")
def zipped(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Server]:
    yield from native_server(ZIPPED, tmp_path_factory.mktemp("zipped"))


def joined_chunks(raw: bytes) -> bytes:
    body = b""
    while raw:
        size, _, rest = raw.partition(b"\r\n")
        body, raw = body + rest[: int(size, 16)], rest[int(size, 16) + 2 :]
    return body


def test_the_comment_is_a_part_of_a_compressed_event_stream(zipped: Server) -> None:
    with connect(zipped.port) as sock:
        sock.sendall(b"GET /idle HTTP/1.1\r\nHost: x\r\nAccept-Encoding: gzip\r\n\r\n")
        raw = read_until(sock, END)
    assert b"content-encoding: gzip" in raw
    data = zlib.decompress(joined_chunks(body_of(raw)), 31)
    first, last = data.find(b"id: 1"), data.find(b"id: 2")
    assert 0 < first < data.find(b": ping\n\n") < last
    assert data.count(b": ping\n\n") == 2


@pytest.fixture(scope="module")
def limited(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Server]:
    yield from native_server(LIMITED, tmp_path_factory.mktemp("limited"))


DECLARED = b"Content-Length: 200000000\r\n\r\n"
UNSENT = {
    "over-the-route-limit": (b"POST /items", DECLARED, b"413"),
    "asking-to-continue": (b"POST /items", b"Expect: 100-continue\r\n" + DECLARED, b"413"),
    "chunk-over-the-limit": (b"POST /items", b"Transfer-Encoding: chunked\r\n\r\n50\r\n", b"413"),
    "unknown-path": (b"POST /nowhere", DECLARED, b"404"),
    "unknown-method": (b"DELETE /items", DECLARED, b"405"),
}


@pytest.mark.parametrize(("line", "rest", "status"), list(UNSENT.values()), ids=list(UNSENT))
def test_a_body_the_route_does_not_take_is_answered_before_it_is_sent(
    limited: Server, line: bytes, rest: bytes, status: bytes
) -> None:
    with connect(limited.port) as sock:
        sock.sendall(line + b" HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n" + rest)
        assert read_until(sock, b"\r\n\r\n").startswith(b"HTTP/1.1 " + status)


def test_a_handler_that_reads_the_body_of_an_unknown_path_gets_all_of_it(layered: Server) -> None:
    with connect(layered.port) as sock:
        sock.sendall(b"POST /nowhere HTTP/1.1\r\nHost: x\r\nContent-Length: 100000\r\n\r\n" + b"a" * 100000)
        assert read_until(sock, b"}").endswith(b'{"size":100000}')


@pytest.fixture(scope="module")
def sockets(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Server]:
    servers = native_server(SOCKETS, tmp_path_factory.mktemp("sockets"))
    server = next(servers)
    with opened(server.port), connect(server.port):
        yield server
        assert next(servers, None) is None


def opened(port: int) -> socket.socket:
    sock = connect(port)
    sock.sendall(socket_request("/echo", {}))
    assert read_until(sock, b"\r\n\r\n").startswith(b"HTTP/1.1 101")
    return sock


def flood(sock: socket.socket, until: float) -> None:
    pongs = masked_frame(PONG, b"") * 10000
    while time.monotonic() < until:
        sock.sendall(pongs)


def test_a_socket_that_sends_frames_without_a_pause_leaves_turns_to_the_others(sockets: Server) -> None:
    with opened(sockets.port) as busy, ThreadPoolExecutor(1) as pool:
        until = time.monotonic() + 2
        sending = pool.submit(flood, busy, until)
        asked_in_time = 0
        while time.monotonic() < until - 0.5:
            listed(sockets.port, b"/openapi.json")
            asked_in_time += time.monotonic() < until
        sending.result()
        busy.sendall(masked_frame(TEXT, b"after"))
        assert read_frame(busy).payload == b"echo: after"
    assert asked_in_time >= 3


def test_a_socket_whose_client_reads_late_gets_every_message_in_order(sockets: Server) -> None:
    texts = [f"{i:05}".encode() * 200 for i in range(3000)]
    with opened(sockets.port) as sock, ThreadPoolExecutor(1) as pool:
        sending = pool.submit(sock.sendall, b"".join(masked_frame(TEXT, text) for text in texts))
        time.sleep(0.5)
        assert [read_frame(sock).payload for _ in texts] == [b"echo: " + text for text in texts]
        sending.result()


def test_a_socket_dropped_in_the_middle_of_a_message_leaves_no_block(sockets: Server) -> None:
    for cut in (1, 5, 60):
        with opened(sockets.port) as sock, contextlib.suppress(OSError):
            sock.sendall(masked_frame(TEXT, b"x" * 100)[:cut])
    with opened(sockets.port) as sock:
        sock.sendall(masked_frame(TEXT, b"hi"))
        assert read_frame(sock).payload == b"echo: hi"


@pytest.fixture(scope="module")
def raw_exe(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build_native(PROGRAM, tmp_path_factory.mktemp("stopped"))


def test_an_endless_stream_ends_when_the_graceful_timeout_is_over(raw_exe: Path, tmp_path: Path) -> None:
    server = start_native(raw_exe, tmp_path / "native.log", "--timeout-graceful-shutdown", "1")
    with asked(server.port, b"/ticks/1000") as sock:
        read_until(sock, b"tick 0\n\r\n")
        code, log = server.stop(signal.SIGTERM)
    assert (code, failures(log)) == (0, [])
    assert "ERROR:    Cancel 1 running task(s), timeout graceful shutdown exceeded\n" in log
    assert "INFO:     Application shutdown complete.\n" in log


def test_the_error_log_names_the_class_and_the_line_of_an_exception(raw_exe: Path, tmp_path: Path) -> None:
    server = start_native(raw_exe, tmp_path / "native.log")
    assert cut_short(server, b"/broken", b"6\r\nfirst\n\r\n")
    line = PROGRAM.read_text().splitlines().index('    raise ValueError("boom")') + 1
    log = server.stop()[1]
    assert "ERROR:    Exception in ASGI application\nTraceback (most recent call last):\n" in log
    assert re.search(rf'  File ".*", line {line}, in \w+\nValueError: boom\n', log)


@pytest.mark.parametrize("name", [b"X%00Y", b"X%0D%0AY", b"X%20Y", b""])
def test_a_header_whose_name_is_no_token_is_never_sent(tmp_path_factory: pytest.TempPathFactory, name: bytes) -> None:
    for server in native_server(HEADERS, tmp_path_factory.mktemp("headers")):
        with asked(server.port, b"/named?name=" + name, b"1.0") as sock:
            head = read_remaining(sock).partition(b"\r\n\r\n")[0].lower()
        assert head.startswith(b"http/1.1 500 ") or head.startswith(b"http/1.0 500 ")
        assert b"\nx" not in head
