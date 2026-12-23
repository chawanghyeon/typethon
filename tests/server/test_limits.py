import contextlib
import os
import re
import signal
import socket
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from support.http_harness import GET, Reply, Running, Wire, ask, build_harness
from support.native import write_files
from uvicorn.middleware.proxy_headers import _TrustedHosts

HANG = b"GET /hang HTTP/1.1\r\nHost: a\r\n\r\n"
POST = b"POST /echo HTTP/1.1\r\nHost: a\r\nContent-Length: %d\r\n\r\n"
CHUNKED = b"POST /echo HTTP/1.1\r\nHost: a\r\nTransfer-Encoding: chunked\r\n\r\n%x\r\n%s\r\n0\r\n\r\n"
LINE = re.compile(rb'INFO:     127\.0\.0\.1:\d+ - "GET / HTTP/1\.1" 200 OK')
TRUSTED = [
    "",
    "*",
    "127.0.0.1",
    "10.0.0.0/8, 127.0.0.1",
    "127.0.0.0/8,proxy",
    "::1",
    "127.0.0.1,10.0.0.1/8,2001:DB8::/32",
]
FORWARDED = [
    "1.2.3.4",
    "1.2.3.4, 10.1.1.1",
    "10.9.9.9,10.1.1.1",
    "1.2.3.4:55",
    "[2001:db8::1]:8",
    "5.6.7.8, 2001:db8::1",
    "x, proxy",
    "[1.2.3.4",
    "",
]


@pytest.fixture(scope="module")
def binary(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build_harness(tmp_path_factory.mktemp("limits"))


@pytest.fixture(scope="module")
def cramped(binary: Path) -> Iterator[Running]:
    running = Running.start(binary, "held=1000")
    yield running
    running.stop()


def posted(size: int) -> bytes:
    return POST % size + b"x" * size


def refused(reply: Reply) -> bool:
    return (reply.status, reply.header("connection")) == (503, "close")


@pytest.mark.parametrize("raw", [POST % 2000, posted(2000), CHUNKED % (2000, b"x" * 2000)])
def test_a_body_with_no_room_left_for_it_gets_503_and_the_connection_closes(cramped: Running, raw: bytes) -> None:
    assert refused(ask(cramped.port, raw))
    assert ask(cramped.port, posted(900)).body == b"x" * 900


def test_the_room_for_bodies_is_shared_by_the_connections_and_given_back(cramped: Running) -> None:
    with Wire.open(cramped.port) as first, Wire.open(cramped.port) as gone:
        first.sock.sendall(POST % 900 + b"x" * 700)
        time.sleep(0.2)
        assert refused(ask(cramped.port, posted(500)))
        gone.sock.sendall(POST % 90 + b"x" * 50)
        first.sock.sendall(b"x" * 200)
        assert first.reply().body == b"x" * 900
    time.sleep(0.2)
    assert ask(cramped.port, posted(1000)).status == 200


def logging_server(binary: Path) -> tuple[Running, int]:
    reader, writer = os.pipe()
    running = Running.start(binary, "log", stdout=writer)
    os.close(writer)
    return running, reader


def test_a_server_whose_log_has_no_reader_keeps_answering(binary: Path) -> None:
    running, reader = logging_server(binary)
    os.close(reader)
    assert [ask(running.port, GET).status for _ in range(3)] == [200, 200, 200]
    running.stop()


def read_all(reader: int) -> bytes:
    data = b""
    while part := os.read(reader, 65536):
        data += part
    os.close(reader)
    return data


def test_a_log_nobody_reads_drops_lines_and_never_holds_a_request(binary: Path) -> None:
    running, reader = logging_server(binary)
    with Wire.open(running.port) as wire:
        for _ in range(3000):
            assert wire.ask(GET).body == b"hello"
    running.stop()
    lines = read_all(reader).split(b"\n")[:-1]
    assert 0 < len(lines) < 3000
    assert [line for line in lines if not LINE.fullmatch(line)] == []


def stays_open(wire: Wire, piece: bytes, seconds: float) -> bool:
    wire.sock.settimeout(0.1)
    ends = time.monotonic() + seconds
    while time.monotonic() < ends:
        try:
            wire.sock.sendall(piece)
            if wire.sock.recv(1) == b"":
                return False
        except TimeoutError:
            continue
        except OSError:
            return False
    return True


@pytest.mark.parametrize(
    ("start", "piece", "open_after"),
    [(GET[:-2] + b"X: ", b"x", False), (POST % 100000, b"x" * 5, False), (POST % 100000, b"x" * 400, True)],
    ids=["head", "slow-body", "steady-body"],
)
def test_a_request_that_trickles_in_is_cut_and_a_steady_upload_is_not(
    binary: Path, start: bytes, piece: bytes, open_after: bool
) -> None:
    running = Running.start(binary, "stall=1000")
    with Wire.open(running.port) as wire:
        wire.sock.sendall(start)
        assert stays_open(wire, piece, 4) == open_after
    running.stop()


def test_the_graceful_timeout_cancels_what_still_runs_and_then_shuts_down(binary: Path) -> None:
    running = Running.start(binary, "graceful=1")
    with Wire.open(running.port) as wire:
        wire.sock.sendall(HANG)
        time.sleep(0.2)
        running.proc.send_signal(signal.SIGTERM)
        assert wire.reply().status == 500
    err = running.finish()
    assert "ERROR:    Cancel 1 running task(s), timeout graceful shutdown exceeded\n" in err
    assert "INFO:     Application shutdown complete.\n" in err


def still_running(running: Running, number: signal.Signals) -> bool:
    running.proc.send_signal(number)
    with contextlib.suppress(subprocess.TimeoutExpired):
        running.proc.wait(timeout=0.7)
    return running.proc.poll() is None


def test_only_a_second_ctrl_c_ends_a_shutdown_that_waits(binary: Path) -> None:
    running = Running.start(binary)
    with Wire.open(running.port) as wire:
        wire.sock.sendall(HANG)
        time.sleep(0.2)
        assert [still_running(running, number) for number in (signal.SIGINT, signal.SIGTERM)] == [True, True]
        running.proc.send_signal(signal.SIGINT)
        err = running.finish()
    assert "INFO:     Waiting for connections to close. (CTRL+C to force quit)\n" in err
    assert "Waiting for application shutdown." not in err
    assert "Finished server process" in err


def turned_away(port: int) -> bool:
    with socket.create_connection(("127.0.0.1", port), timeout=5) as sock:
        try:
            return sock.recv(1) == b""
        except ConnectionResetError:
            return True


def test_refused_connections_are_logged_at_most_once_a_second(binary: Path) -> None:
    running = Running.start(binary, "conns=1")
    with Wire.open(running.port) as wire:
        wire.sock.sendall(GET)
        assert wire.reply().status == 200
        assert [turned_away(running.port) for _ in range(5)] == [True] * 5
        time.sleep(1.1)
        assert turned_away(running.port)
    lines = [line for line in running.stop().splitlines() if "Refused" in line]
    message = "WARNING:  Refused {} connection(s): 1 are open"
    assert lines == [message.format(1), message.format(5)]


def seen_client(trusted: str, forwarded: str) -> str:
    hosts = _TrustedHosts(trusted)
    return (hosts.get_trusted_client_address(forwarded)[0] if "127.0.0.1" in hosts else "") or "127.0.0.1"


@pytest.mark.parametrize("trusted", TRUSTED)
def test_the_client_a_proxy_forwards_for_is_the_one_uvicorn_picks(binary: Path, trusted: str) -> None:
    running = Running.start(binary, trusted=trusted)
    asked = [b"GET /info HTTP/1.1\r\nHost: a\r\nX-Forwarded-For: %s\r\n\r\n" % value.encode() for value in FORWARDED]
    found = [ask(running.port, raw).body.decode().rpartition("|")[2] for raw in asked]
    running.stop()
    assert found == [seen_client(trusted, value) for value in FORWARDED]


NO_LIMIT = 2**63 - 1
V2 = "sys/fs/cgroup"
V1 = "sys/fs/cgroup/memory"
GROUPS: dict[str, tuple[str, dict[str, str], int]] = {
    "no-files": ("", {}, NO_LIMIT),
    "v2-root": ("0::/\n", {f"{V2}/memory.max": "5000\n"}, 5000),
    "v2-own-group": ("0::/a/b\n", {f"{V2}/a/b/memory.max": "7000\n", f"{V2}/a/memory.max": "max\n"}, 7000),
    "v2-parent-is-lower": ("0::/a/b\n", {f"{V2}/a/b/memory.max": "7000\n", f"{V2}/a/memory.max": "6000\n"}, 6000),
    "v2-max": ("0::/a\n", {f"{V2}/a/memory.max": "max\n"}, NO_LIMIT),
    "v2-other-group": ("0::/a\n", {f"{V2}/b/memory.max": "5000\n"}, NO_LIMIT),
    "v1": ("5:cpu:/a\n4:memory:/a\n0::/a\n", {f"{V1}/a/memory.limit_in_bytes": "8000\n"}, 8000),
    "v1-in-a-container": ("4:memory:/docker/x\n", {f"{V1}/memory.limit_in_bytes": "9000\n"}, 9000),
    "v1-other-kind": ("4:cpu:/a\n", {f"{V1}/a/memory.limit_in_bytes": "8000\n"}, NO_LIMIT),
}


@pytest.mark.parametrize("name", GROUPS)
def test_the_memory_limit_of_the_container_is_read_from_its_cgroup(binary: Path, tmp_path: Path, name: str) -> None:
    own, limits, expected = GROUPS[name]
    write_files(tmp_path, {"proc/self/cgroup": own, **limits})
    result = subprocess.run([str(binary), "limit", str(tmp_path)], capture_output=True, text=True, check=True)
    assert int(result.stdout) == expected
