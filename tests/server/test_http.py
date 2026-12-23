import random
import re
import signal
import socket
import struct
import time
from collections.abc import Iterator
from http.cookies import _unquote
from pathlib import Path
from urllib.parse import parse_qsl, quote, unquote

import pytest
from starlette.routing import compile_path
from support.http_harness import GET, Running, Wire, ask, build_harness

FULL = b"POST /echo HTTP/1.1\r\nHost: a\r\nContent-Length: 11\r\n\r\nhello world"
CHUNKED = b"POST /echo HTTP/1.1\r\nHost: a\r\nTransfer-Encoding: chunked\r\n\r\n5\r\nhello\r\n0\r\n\r\n"
CHUNK_HEAD = b"POST / HTTP/1.1\r\nHost: a\r\nTransfer-Encoding: chunked\r\n\r\n"
LENGTH_HEAD = b"POST / HTTP/1.1\r\nHost: a\r\nContent-Length: 1\r\n"

INVALID = {
    "bare-cr": b"GET / HTTP/1.1\r\nHost: x\rX: y\r\n\r\n",
    "bare-lf": b"GET / HTTP/1.1\nHost: x\n\n",
    "bare-lf-in-header": b"GET / HTTP/1.1\r\nHost: x\nX: y\r\n\r\n",
    "duplicate-length": LENGTH_HEAD + b"Content-Length: 1\r\n\r\na",
    "conflicting-length": LENGTH_HEAD + b"Content-Length: 2\r\n\r\nab",
    "length-list": b"POST / HTTP/1.1\r\nHost: a\r\nContent-Length: 1, 1\r\n\r\na",
    "length-sign": b"POST / HTTP/1.1\r\nHost: a\r\nContent-Length: +1\r\n\r\na",
    "length-and-encoding": LENGTH_HEAD + b"Transfer-Encoding: chunked\r\n\r\n0\r\n\r\n",
    "encoding-and-length": CHUNK_HEAD[:-2] + b"Content-Length: 1\r\n\r\n0\r\n\r\n",
    "encoding-twice": CHUNK_HEAD[:-2] + b"Transfer-Encoding: chunked\r\n\r\n0\r\n\r\n",
    "unknown-encoding": b"POST / HTTP/1.1\r\nHost: a\r\nTransfer-Encoding: gzip, chunked\r\n\r\n0\r\n\r\n",
    "encoding-in-1.0": b"POST / HTTP/1.0\r\nTransfer-Encoding: chunked\r\n\r\n0\r\n\r\n",
    "chunk-not-hex": CHUNK_HEAD + b"zz\r\n",
    "chunk-empty": CHUNK_HEAD + b"\r\n",
    "chunk-negative": CHUNK_HEAD + b"-1\r\n",
    "chunk-too-long": CHUNK_HEAD + b"1" + b"0" * 20 + b"\r\n",
    "chunk-without-crlf": CHUNK_HEAD + b"1\r\nab0\r\n\r\n",
    "chunk-bare-lf": CHUNK_HEAD + b"1\nA\r\n0\r\n\r\n",
    "chunk-extension-control": CHUNK_HEAD + b"1;a\x01\r\nA\r\n0\r\n\r\n",
    "space-before-colon": b"GET / HTTP/1.1\r\nHost : x\r\n\r\n",
    "obs-fold": b"GET / HTTP/1.1\r\nHost: x\r\n y\r\n\r\n",
    "nul-in-value": b"GET / HTTP/1.1\r\nHost: a\r\nX: a\x00b\r\n\r\n",
    "bad-version": b"GET / HTTP/2.0\r\nHost: a\r\n\r\n",
    "no-version": b"GET /\r\n\r\n",
    "lowercase-method": b"get / HTTP/1.1\r\nHost: a\r\n\r\n",
    "unknown-method": b"FOO / HTTP/1.1\r\nHost: a\r\n\r\n",
    "no-slash": b"GET x HTTP/1.1\r\nHost: a\r\n\r\n",
    "double-space": b"GET  / HTTP/1.1\r\nHost: a\r\n\r\n",
    "no-host": b"GET / HTTP/1.1\r\n\r\n",
    "two-hosts": b"GET / HTTP/1.1\r\nHost: a\r\nHost: a\r\n\r\n",
    "non-ascii-target": "GET /é HTTP/1.1\r\nHost: a\r\n\r\n".encode(),
}

PATHS = [
    "/path/a%20b",
    "/path/%FF",
    "/path/%E2%82",
    "/path/%E2%82%AC%F0%9F%98%80",
    "/path/%ED%A0%80",
    "/path/%C0%AF",
    "/path/a+b",
    "/path/%zz%4",
    "/path/%00x",
    "/path/%F0%9F%98",
    "/path/100%",
    "/path/x#y",
    "/path/%e2%82%ac",
]

QUERIES = [
    "a=1&b=2",
    "a=1&&b",
    "x=%E2%82%AC&y=%FF",
    "a+b=c+d",
    "=v&k=",
    "a=b=c",
    "%zz=%4",
    "k=%e2%82",
    "&",
    "a;b=c",
    "",
]

COOKIES = [
    b"a=1; b=2",
    b"  a = 1 ;b=2  ",
    b"=x; y",
    b'a="q\\"r"',
    b'a="\\101\\102\\377"',
    b"a=1; a=2",
    b";;",
    b"k=v=w",
    b'"x"',
    b'a="',
    b"a=\xe9",
    b'a="\\\\n"',
    b"a=b;;c=d;",
    b'q="\\0"',
    b"a=\t1\t",
]

ROUTES = [
    ("/items/{id}", "/items/5"),
    ("/items/{id:int}", "/items/5"),
    ("/items/{id:int}", "/items/x"),
    ("/items/{id:int}", "/items/5%0A"),
    ("/items/{id}", "/items/5%0A"),
    ("/files/{p:path}", "/files/a/b/c"),
    ("/files/{p:path}", "/files/a%0Ab"),
    ("/files/{p:path}/edit", "/files/a/b/edit"),
    ("/f/{x:float}", "/f/1.5"),
    ("/f/{x:float}", "/f/1."),
    ("/f/{x:float}.json", "/f/1.5.json"),
    ("/f/{x:float}.5", "/f/1.5"),
    ("/f/{x:float}5", "/f/12.345"),
    ("/f/{x:float}{y:int}", "/f/1.25"),
    ("/i/{x:int}{y:int}", "/i/123"),
    ("/u/{u:uuid}/{n:int}", "/u/123e4567-e89b-12d3-a456-426614174000/7"),
    ("/s/{a}-{b}-{c}", "/s/1-2-3-4"),
    ("/p/{a:path}/{b:path}", "/p/x/y/z/"),
    ("/u/{u:uuid}", "/u/123e4567-e89b-12d3-a456-426614174000"),
    ("/u/{u:uuid}", "/u/123"),
    ("/{a}/{b}", "/x/y"),
    ("/{a}/{a}", "/x/y"),
    ("/{a:nope}", "/x"),
    ("/a{b", "/a{b"),
    ("/static", "/static"),
    ("/static", "/static/"),
    ("/{a}{b}", "/xy"),
]

SLASHES = [
    ("/items/", "/items"),
    ("/items", "/items/"),
    ("/items/{id}", "/items/5/"),
    ("/", "/"),
    ("/a", "/b"),
    ("/a/", "/a//"),
]

DATE = re.compile(r"[A-Z][a-z]{2}, \d{2} [A-Z][a-z]{2} \d{4} \d{2}:\d{2}:\d{2} GMT")
STATUSES = {200, 400, 404, 413, 431, 500}


@pytest.fixture(scope="module")
def binary(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build_harness(tmp_path_factory.mktemp("http"))


@pytest.fixture(scope="module")
def server(binary: Path) -> Iterator[Running]:
    running = Running.start(binary)
    yield running
    running.stop()


def alive(port: int) -> None:
    assert ask(port, GET).body == b"hello"


def encoded(pairs: list[tuple[str, str]]) -> bytes:
    return "".join(f"{key}={value}\n" for key, value in pairs).encode()


def cookie_parser(cookie_string: str) -> list[tuple[str, str]]:
    found: dict[str, str] = {}
    for chunk in cookie_string.split(";"):
        key, val = chunk.split("=", 1) if "=" in chunk else ("", chunk)
        key, val = key.strip(), val.strip()
        if key or val:
            found[key] = _unquote(val)
    return list(found.items())


def starlette_regex(pattern: str) -> re.Pattern[str] | None:
    try:
        return compile_path(pattern)[0]
    except (AssertionError, ValueError):
        return None


def expected_match(pattern: str, path: str) -> str:
    regex = starlette_regex(pattern)
    if regex is None:
        return "invalid"
    found = regex.match(unquote(path))
    return "none" if found is None else "match:" + "".join(f"{k}={v}|" for k, v in found.groupdict().items())


def expected_slashes(pattern: str, path: str) -> str:
    regex = starlette_regex(pattern)
    if regex is None:
        return "invalid"
    alternative = path.rstrip("/") if path.endswith("/") else path + "/"
    return alternative if path != "/" and regex.match(alternative) else "none"


def test_a_plain_request_gets_the_headers_uvicorn_adds_in_its_order(server: Running) -> None:
    reply = ask(server.port, GET)
    assert (reply.status, reply.body) == (200, b"hello")
    assert [key for key, _ in reply.headers] == ["date", "server", "content-type", "content-length"]
    assert reply.header("server") == "uvicorn"
    assert DATE.fullmatch(reply.header("date") or "")


def test_pipelined_requests_are_answered_in_order(server: Running) -> None:
    with Wire.open(server.port) as wire:
        wire.sock.sendall(b"".join(b"GET /path/%d HTTP/1.1\r\nHost: a\r\n\r\n" % n for n in range(5)))
        assert [wire.reply().body for _ in range(5)] == [b"/path/%d" % n for n in range(5)]


def test_header_names_are_lowercased_and_values_kept_for_heads_of_every_size_on_one_connection(server: Running) -> None:
    with Wire.open(server.port) as wire:
        for size in [10, 3000, 5, 70, 1500, 0, 20000]:
            pairs = [("Host", "a"), ("X-Mixed-CASE", "v" * size), ("ACCEPT", "*/*"), ("X-Latin", "\xe9t\xe9")]
            head = "".join(f"{key}: {value}\r\n" for key, value in pairs)
            wire.sock.sendall(b"GET /headers HTTP/1.1\r\n" + head.encode("latin-1") + b"\r\n")
            expected = "".join(f"{key.lower()}: {value}\n" for key, value in pairs)
            assert wire.reply().body == expected.encode("latin-1")


def test_a_decoded_path_and_a_plain_path_alternate_on_one_connection(server: Running) -> None:
    with Wire.open(server.port) as wire:
        for target in ["/path/a%20b", "/path/ab", "/path/%E2%82%AC", "/path/", "/path/x+y", "/path/%FF", "/path/c"]:
            wire.sock.sendall(b"GET %s?k=v&a=%%20 HTTP/1.1\r\nHost: a\r\n\r\n" % target.encode())
            assert wire.reply().body == unquote(target, errors="replace").encode()


def test_a_kept_connection_wakes_for_the_next_request_after_it_waited(server: Running) -> None:
    with Wire.open(server.port) as wire:
        found = []
        for _ in range(3):
            time.sleep(0.05)
            wire.sock.sendall(GET)
            found.append(wire.reply().body)
    assert found == [b"hello"] * 3


def test_a_request_delivered_one_byte_at_a_time_is_the_same_request(server: Running) -> None:
    with Wire.open(server.port) as wire:
        for n in range(len(FULL)):
            wire.sock.sendall(FULL[n : n + 1])
        assert wire.reply().body == b"hello world"
        assert wire.ask(GET).body == b"hello"


def test_chunked_request_bodies_may_carry_extensions_and_trailers(server: Running) -> None:
    raw = CHUNKED.replace(b"5\r\nhello\r\n0\r\n\r\n", b"5;ext=1\r\nhello\r\n6\r\n world\r\n0\r\nX-Trailer: 1\r\n\r\n")
    assert ask(server.port, raw).body == b"hello world"


@pytest.mark.parametrize("raw", list(INVALID.values()), ids=list(INVALID))
def test_a_request_that_could_be_smuggled_gets_the_400_answer_and_the_connection_closes(
    server: Running, raw: bytes
) -> None:
    with Wire.open(server.port) as wire:
        wire.sock.sendall(raw)
        reply = wire.reply()
        assert (reply.status, reply.body) == (400, b"Invalid HTTP request received.")
        assert reply.header("connection") == "close"
        assert wire.sock.recv(1) == b""
    alive(server.port)


def test_an_oversized_head_and_too_many_headers_get_431(server: Running) -> None:
    assert ask(server.port, b"GET / HTTP/1.1\r\nHost: a\r\nX: " + b"a" * 70000 + b"\r\n\r\n").status == 431
    many = b"".join(b"X-%d: 1\r\n" % n for n in range(101))
    assert ask(server.port, b"GET / HTTP/1.1\r\nHost: a\r\n" + many + b"\r\n").status == 431
    alive(server.port)


def test_a_declared_body_over_the_limit_gets_413(server: Running) -> None:
    assert ask(server.port, b"POST /echo HTTP/1.1\r\nHost: a\r\nContent-Length: 99999999999\r\n\r\n").status == 413
    alive(server.port)


def test_expect_100_continue_is_answered_before_the_body_is_read(server: Running) -> None:
    with Wire.open(server.port) as wire:
        wire.sock.sendall(b"POST /echo HTTP/1.1\r\nHost: a\r\nExpect: 100-continue\r\nContent-Length: 5\r\n\r\n")
        assert wire.reply().status == 100
        wire.sock.sendall(b"hello")
        assert wire.reply().body == b"hello"


def test_head_answers_without_a_body_and_keeps_the_connection_in_step(server: Running) -> None:
    with Wire.open(server.port) as wire:
        wire.sock.sendall(b"HEAD / HTTP/1.1\r\nHost: a\r\n\r\n" + GET)
        head = wire.reply(head=True)
        assert (head.status, head.header("content-length"), head.body) == (200, "5", b"")
        assert wire.reply().body == b"hello"


@pytest.mark.parametrize("raw", [b"GET / HTTP/1.1\r\nHost: a\r\nConnection: close\r\n\r\n", b"GET / HTTP/1.0\r\n\r\n"])
def test_connection_close_and_http_1_0_end_the_connection_after_the_answer(server: Running, raw: bytes) -> None:
    with Wire.open(server.port) as wire:
        wire.sock.sendall(raw)
        assert wire.reply().body == b"hello"
        assert wire.closed()


def test_a_response_without_a_length_is_chunked_as_uvicorn_does(server: Running) -> None:
    for path, body in [("/nolen", b"nolen"), ("/chunked", b"chunked-body")]:
        reply = ask(server.port, b"GET %s HTTP/1.1\r\nHost: a\r\n\r\n" % path.encode())
        assert (reply.header("transfer-encoding"), reply.header("content-length"), reply.body) == (
            "chunked",
            None,
            body,
        )


def everything(port: int, raw: bytes) -> bytes:
    with Wire.open(port) as wire:
        wire.sock.sendall(raw)
        while wire.fill():
            pass
        return wire.buf


def test_a_chunked_response_to_http_1_0_is_the_plain_body(server: Running) -> None:
    head, _, body = everything(server.port, b"GET /chunked HTTP/1.0\r\n\r\n").partition(b"\r\n\r\n")
    assert b"transfer-encoding" not in head.lower() and head.endswith(b"Connection: close")
    assert body == b"chunked-body"


def test_a_repeated_length_is_sent_once_and_close_among_other_tokens_closes(server: Running) -> None:
    head, _, body = everything(server.port, b"GET /repeat HTTP/1.1\r\nHost: a\r\n\r\n").partition(b"\r\n\r\n")
    assert (head.count(b"content-length: 3"), head.count(b"onnection: "), body) == (1, 1, b"abc")


def test_an_absolute_target_is_a_path_no_route_has(server: Running) -> None:
    assert ask(server.port, b"GET http://a/path/x HTTP/1.1\r\nHost: a\r\n\r\n").status == 404


@pytest.mark.parametrize("path", ["/inject", "/mismatch", "/conflict"])
def test_a_bad_response_becomes_a_500_and_cannot_inject_headers(server: Running, path: str) -> None:
    reply = ask(server.port, b"GET %s HTTP/1.1\r\nHost: a\r\n\r\n" % path.encode())
    assert (reply.status, reply.body) == (500, b"Internal Server Error")
    assert reply.header("x-evil") is None and reply.header("connection") == "close"
    alive(server.port)


def test_large_bodies_go_both_ways(server: Running) -> None:
    body = random.Random(3).randbytes(5 << 20)
    assert (
        ask(server.port, b"POST /echo HTTP/1.1\r\nHost: a\r\nContent-Length: %d\r\n\r\n" % len(body) + body).body
        == body
    )
    assert len(ask(server.port, b"GET /big HTTP/1.1\r\nHost: a\r\n\r\n").body) == 3 << 20


@pytest.mark.parametrize("path", PATHS)
def test_paths_are_decoded_as_urllib_does(server: Running, path: str) -> None:
    assert (
        ask(server.port, b"GET %s?x=1 HTTP/1.1\r\nHost: a\r\n\r\n" % path.encode()).body
        == unquote(path, errors="replace").encode()
    )


@pytest.mark.parametrize("query", QUERIES)
def test_query_pairs_are_parsed_as_parse_qsl_does(server: Running, query: str) -> None:
    reply = ask(server.port, b"GET /q?%s HTTP/1.1\r\nHost: a\r\n\r\n" % query.encode())
    assert reply.body == encoded(parse_qsl(query, keep_blank_values=True))


@pytest.mark.parametrize("value", COOKIES)
def test_cookies_are_parsed_as_starlette_does(server: Running, value: bytes) -> None:
    reply = ask(server.port, b"GET /c HTTP/1.1\r\nHost: a\r\nCookie: " + value + b"\r\n\r\n")
    assert reply.body == encoded(cookie_parser(value.strip(b" \t").decode("latin-1")))


def test_thousands_of_cookies_are_parsed_in_a_moment(server: Running) -> None:
    value = ";".join(f"{n % 5000:x}={n:x}" for n in range(8000)).encode()
    start = time.monotonic()
    replies = [
        ask(server.port, b"GET /c HTTP/1.1\r\nHost: a\r\nCookie: " + value[:60000] + b"\r\n\r\n") for _ in range(10)
    ]
    assert time.monotonic() - start < 1
    assert {reply.body for reply in replies} == {encoded(cookie_parser(value[:60000].decode()))}


def test_a_long_path_is_matched_in_a_moment(server: Running) -> None:
    raw = b"GET /m/items/%s HTTP/1.1\r\nHost: a\r\nX-Pattern: /items/{id}/edit\r\n\r\n" % (b"a" * 60000)
    start = time.monotonic()
    assert ask(server.port, raw).body == b"none"
    assert time.monotonic() - start < 1


@pytest.mark.parametrize(("pattern", "path"), ROUTES)
def test_route_patterns_match_as_starlette_compiles_them(server: Running, pattern: str, path: str) -> None:
    raw = b"GET /m%s HTTP/1.1\r\nHost: a\r\nX-Pattern: %s\r\n\r\n" % (quote(path, safe="/%").encode(), pattern.encode())
    assert ask(server.port, raw).body.decode() == expected_match(pattern, path)


@pytest.mark.parametrize(("pattern", "path"), SLASHES)
def test_redirect_slashes_picks_the_path_starlette_redirects_to(server: Running, pattern: str, path: str) -> None:
    raw = b"GET /r%s HTTP/1.1\r\nHost: a\r\nX-Pattern: %s\r\n\r\n" % (path.encode(), pattern.encode())
    assert ask(server.port, raw).body.decode() == expected_slashes(pattern, path)


def test_a_connection_with_many_requests_leaves_turns_to_the_others(server: Running) -> None:
    count = b"GET /count HTTP/1.1\r\nHost: a\r\n\r\n"
    with Wire.open(server.port) as busy, Wire.open(server.port) as other, Wire.open(server.port) as blocker:
        first = int(ask(server.port, count).body)
        blocker.sock.sendall(count.replace(b"/count", b"/block"))
        time.sleep(0.1)
        busy.sock.sendall(count * 1500)
        other.sock.sendall(count)
        assert int(other.reply().body) - first < 750
        assert [int(busy.reply().body) for _ in range(1500)][-1] == first + 1501


def test_a_slow_reader_of_a_long_stream_does_not_make_the_buffer_grow(server: Running) -> None:
    sock = socket.socket()
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 8192)
    sock.settimeout(10)
    sock.connect(("127.0.0.1", server.port))
    with Wire(sock) as wire:
        sock.sendall(b"GET /flood HTTP/1.1\r\nHost: a\r\n\r\n")
        got = 0
        while got < 3 << 20:
            part = sock.recv(16384)
            assert part
            got += len(part)
            time.sleep(0.0005)
        assert int(ask(server.port, b"GET /cap HTTP/1.1\r\nHost: a\r\n\r\n").body) < 1 << 20
        while not wire.buf.endswith(b"0\r\n\r\n"):
            wire.buf = wire.buf[-8:]
            assert wire.fill()


def test_many_connections_in_the_middle_of_a_request_are_served_together(server: Running) -> None:
    wires = [Wire.open(server.port) for _ in range(60)]
    try:
        for wire in wires:
            wire.sock.sendall(b"GET / HTTP/1.1\r\nHost: a\r\n")
        for wire in wires:
            wire.sock.sendall(b"\r\n")
        assert [wire.reply().body for wire in wires] == [b"hello"] * 60
    finally:
        for wire in wires:
            wire.sock.close()


@pytest.mark.parametrize("raw", [FULL, CHUNKED])
def test_a_client_that_vanishes_at_any_byte_leaves_the_server_serving(server: Running, raw: bytes) -> None:
    for cut in range(len(raw) + 1):
        sock = socket.create_connection(("127.0.0.1", server.port), timeout=10)
        sock.sendall(raw[:cut])
        if cut % 2:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        sock.close()
    alive(server.port)


def test_a_client_that_leaves_a_running_request_does_not_stop_the_answer(server: Running) -> None:
    sock = socket.create_connection(("127.0.0.1", server.port), timeout=10)
    sock.sendall(b"GET /slow HTTP/1.1\r\nHost: a\r\n\r\n")
    sock.close()
    time.sleep(0.6)
    alive(server.port)


def damaged(rng: random.Random, raw: bytes) -> bytes:
    data = bytearray(raw)
    for _ in range(rng.randint(1, 4)):
        at = rng.randrange(len(data))
        kind = rng.randrange(4)
        if kind == 0:
            data[at] = rng.randrange(256)
        elif kind == 1:
            del data[at : at + rng.randint(1, 5)]
        elif kind == 2:
            data[at:at] = data[at : at + rng.randint(1, 8)]
        else:
            data[at:at] = rng.randbytes(rng.randint(1, 4))
    return bytes(data)


def test_random_damage_to_a_request_never_stops_the_server(server: Running) -> None:
    rng = random.Random(1234)
    base = [FULL, CHUNKED, b"GET /q?a=1&b=%FF HTTP/1.1\r\nCookie: a=1\r\nHost: a\r\n\r\n"]
    for n in range(200):
        with Wire.open(server.port) as wire:
            wire.sock.sendall(damaged(rng, base[n % 3]))
            wire.sock.shutdown(socket.SHUT_WR)
            while wire.fill():
                pass
            assert wire.buf == b"" or wire.buf.startswith(b"HTTP/1.1 ")
            assert all(int(status) in STATUSES for status in re.findall(rb"^HTTP/1\.1 (\d+) ", wire.buf, re.MULTILINE))
    alive(server.port)


def test_an_idle_connection_is_closed_after_five_seconds(server: Running) -> None:
    with Wire.open(server.port) as wire:
        started = time.monotonic()
        wire.sock.settimeout(10)
        assert wire.sock.recv(1) == b""
        assert 4.5 <= time.monotonic() - started < 7


def test_start_up_access_and_shutdown_lines_are_printed_as_uvicorn_prints_them(binary: Path) -> None:
    running = Running.start(binary, "log")
    assert running.proc.stdout is not None
    with Wire.open(running.port) as wire:
        wire.sock.sendall(b"GET /path/a%20b?x=1 HTTP/1.1\r\nHost: a\r\nConnection: close\r\n\r\n")
        while wire.fill():
            pass
    line = running.proc.stdout.readline()
    assert re.fullmatch(r'INFO:     127\.0\.0\.1:\d+ - "GET /path/a%20b\?x=1 HTTP/1\.1" 200 OK\n', line)
    err = running.stop()
    expected = [
        r"INFO:     Started server process \[\d+\]",
        r"INFO:     Waiting for application startup\.",
        r"INFO:     Application startup complete\.",
        r"INFO:     Uvicorn running on http://127\.0\.0\.1:\d+ \(Press CTRL\+C to quit\)",
        r"INFO:     Shutting down",
        r"INFO:     Waiting for application shutdown\.",
        r"INFO:     Application shutdown complete\.",
        r"INFO:     Finished server process \[\d+\]",
    ]
    assert len(err.splitlines()) == len(expected)
    assert all(re.fullmatch(pattern, got) for pattern, got in zip(expected, err.splitlines(), strict=True))


def test_stopping_finishes_a_running_request_and_refuses_new_ones(binary: Path) -> None:
    running = Running.start(binary)
    with Wire.open(running.port) as busy, Wire.open(running.port) as idle:
        busy.sock.sendall(b"GET /slow HTTP/1.1\r\nHost: a\r\n\r\n")
        time.sleep(0.1)
        running.proc.send_signal(signal.SIGTERM)
        assert busy.reply().body == b"slow"
        assert idle.closed()
    time.sleep(0.2)
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", running.port), timeout=2)
    running.finish()
