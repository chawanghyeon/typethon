import re
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

import pytest
from support import cache, grouped
from support.native import built_from, named_files, program_c, sanitized
from support.web_client import (
    CLOSE,
    HOST,
    TEXT,
    Reply,
    Request,
    Server,
    available,
    build_native,
    differences,
    failures,
    fastapi_command,
    free_port,
    load_requests,
    load_sessions,
    masked_frame,
    missing_modules,
    needs,
    parse_head,
    read_frame,
    read_frames,
    read_head,
    read_remaining,
    replies,
    send,
    socket_differences,
    socket_replies,
    socket_request,
    socket_session,
    start,
    start_fastapi,
    start_native,
)

from typethon.resolve.project import script

WEB = Path(__file__).parents[1] / "web"
CLIENT = cache.digest(*(p.read_text() for p in (WEB.parent / "support" / "web_client.py", Path(__file__))))
PROGRAMS = sorted(p for p in [*WEB.glob("*.py"), *WEB.glob("*/app/main.py")] if p.with_suffix(".http.json").exists())
ALONE = [p for p in PROGRAMS if p.parent == WEB]
SOCKETS = sorted(p for p in WEB.glob("*.py") if p.with_suffix(".ws.json").exists())


def program_id(program: Path) -> str:
    return program.stem if program.parent == WEB else program.relative_to(WEB).parts[0]


T = TypeVar("T")


def server_of(program: Path) -> grouped.Member:
    code = program_c(program.read_text(), script(program))
    return grouped.Member(program.stem, code, sanitized(program.stem, code))


def built_beside(program: Path, folder: Path) -> Path:
    if program in ALONE:
        grouped.build_together(program, ALONE, server_of)
    grouped.put(server_of(program), folder / program.stem)
    return folder / program.stem


def ask_native(program: Path, tmp_path: Path, ask: Callable[[Server], T]) -> T:
    native = start_native(built_beside(program, tmp_path), tmp_path / "native.log")
    try:
        return ask(native)
    finally:
        code, log = native.stop()
        assert (code, failures(log)) == (0, [])


def ask_fastapi(program: Path, tmp_path: Path, ask: Callable[[Server], T]) -> T:
    reference = start_fastapi(program, tmp_path / "fastapi.log")
    try:
        return ask(reference)
    finally:
        reference.stop()


def compared(
    program: Path, tmp_path: Path, given: Path, ask: Callable[[Server, T | None], T], signed: bool
) -> tuple[T, T]:
    source = program.read_text()
    asked = (cache.surroundings(source), given.read_text(), CLIENT)
    server = server_of(program)
    native = (cache.toolchain(), server.flags, built_from(server.code), asked)
    reference = (cache.host(), source, named_files(source, script(program)), asked)

    def both() -> tuple[T, T]:
        got = ask_native(program, tmp_path, lambda server: ask(server, None))
        return got, ask_fastapi(program, tmp_path, lambda server: ask(server, got))

    if signed:
        return cache.observed("signed", (native, reference), both)
    got = cache.observed("answers", native, lambda: ask_native(program, tmp_path, lambda server: ask(server, None)))
    return got, cache.observed(
        "fastapi", reference, lambda: ask_fastapi(program, tmp_path, lambda server: ask(server, None))
    )


@pytest.mark.parametrize("program", PROGRAMS, ids=program_id)
def test_server_answers_as_fastapi_does(program: Path, tmp_path: Path) -> None:
    needs(missing_modules(program.read_text()))
    requests, given = load_requests(program), program.with_suffix(".http.json")

    def ask(server: Server, before: list[Reply] | None) -> list[Reply]:
        return replies(server, requests, None if before is None else [reply.cookie for reply in before])

    got, want = compared(program, tmp_path, given, ask, any(request.jar for request in requests))
    assert [d for r, g, w in zip(requests, got, want, strict=True) for d in differences(r, g, w)] == []


@pytest.mark.parametrize("program", SOCKETS, ids=lambda p: p.stem)
def test_sockets_answer_as_fastapi_does(program: Path, tmp_path: Path) -> None:
    needs([*missing_modules(program.read_text()), *([] if available("websockets") else ["websockets"])])
    given = program.with_suffix(".ws.json")
    got, want = compared(program, tmp_path, given, lambda server, _: socket_replies(server, program), False)
    paths = [str(item["path"]) for item in load_sessions(program)]
    assert [d for p, g, w in zip(paths, got, want, strict=True) for d in socket_differences(p, g, w)] == []


def test_a_socket_echoes_text_and_closes_with_the_code_it_was_given(tmp_path: Path) -> None:
    program = WEB / "sockets_echo.py"
    native = start_native(build_native(program, tmp_path), tmp_path / "native.log")
    steps = [["text", "hi"], ["ping", "p"], ["close", 1000, "bye"]]
    try:
        seen = socket_session(native.port, {"path": "/echo", "send": steps})
    finally:
        code, log = native.stop()
    payloads = [(frame.opcode, frame.payload) for frame in seen.frames]
    assert (seen.status, payloads[:2]) == (101, [(1, b"echo: hi"), (10, b"p")])
    assert payloads[2][0] == 8 and payloads[2][1].startswith(b"\x03\xe8")
    assert (code, failures(log)) == (0, [])


def seconds_until_the_end(port: int, path: str, sent: list[bytes]) -> float:
    with socket.create_connection((HOST, port), timeout=5) as connection:
        connection.sendall(socket_request(path, {}))
        read_head(connection)
        for frame in sent:
            connection.sendall(frame)
        read_frames(connection, bool(sent))
        started = time.monotonic()
        assert read_remaining(connection) == b""
        return time.monotonic() - started


def test_the_connection_of_a_closed_socket_ends_at_once(tmp_path: Path) -> None:
    native = start_native(build_native(WEB / "sockets_closing.py", tmp_path), tmp_path / "native.log")
    bye, broken = masked_frame(CLOSE, b"\x03\xe8"), b"\xf1\x80\x00\x00\x00\x00"
    cases: list[tuple[str, list[bytes]]] = [("/closed/4001", []), ("/closed-early", []), ("/left", [])]
    cases += [("/two-tasks", []), ("/asleep", [bye]), ("/asleep", [broken])]
    try:
        waited = [(path, seconds_until_the_end(native.port, path, sent)) for path, sent in cases]
    finally:
        code, log = native.stop()
    assert [path for path, seconds in waited if seconds > 1] == []
    assert (code, failures(log)) == (0, [])


def joined(port: int, client: int, clients: list[socket.socket]) -> None:
    connection = socket.create_connection((HOST, port), timeout=5)
    connection.sendall(socket_request(f"/ws/{client}", {}))
    assert parse_head(read_head(connection))[0] == 101
    clients.append(connection)


def test_a_module_object_keeps_the_sockets_of_several_clients(tmp_path: Path) -> None:
    native = start_native(build_native(WEB / "sockets_manager.py", tmp_path), tmp_path / "native.log")
    clients: list[socket.socket] = []
    try:
        for client in (1, 2):
            joined(native.port, client, clients)
        one, two = clients
        one.sendall(masked_frame(TEXT, b"hi"))
        seen = [read_frame(one).payload, read_frame(one).payload, read_frame(two).payload]
        two.sendall(masked_frame(CLOSE, b"\x03\xe8"))
        seen.append(read_frame(one).payload)
    finally:
        for connection in clients:
            connection.close()
        code, log = native.stop()
    assert seen == [b"You wrote: hi", b"Client #1 says: hi", b"Client #1 says: hi", b"Client #2 left the chat"]
    assert (code, failures(log)) == (0, [])


def bind_failure(command: list[str]) -> tuple[int, list[str]]:
    result = subprocess.run(command, capture_output=True, text=True, timeout=120, check=False)
    return result.returncode, [line for line in result.stderr.splitlines() if "error while attempting to bind" in line]


def test_a_port_in_use_stops_the_server_as_uvicorn_does(tmp_path: Path) -> None:
    program = WEB / "entrypoint.py"
    exe = build_native(program, tmp_path)
    with socket.socket() as held:
        held.bind((HOST, 0))
        held.listen()
        port = held.getsockname()[1]
        code, lines = bind_failure([str(exe), "--host", HOST, "--port", str(port)])
        reference = None if missing_modules("") else bind_failure(fastapi_command(program, port))
    where = re.escape(f"('{HOST}', {port}): address already in use")
    message = rf"ERROR:    \[Errno \d+\] error while attempting to bind on address {where}"
    assert (code, [bool(re.fullmatch(message, line)) for line in lines]) == (3, [True])
    assert reference is None or reference[0] == code


@pytest.mark.parametrize(
    "flag", ["--port=x", "--port", "--timeout-graceful-shutdown=1.5", "--timeout-graceful-shutdown"]
)
def test_a_bad_command_line_is_refused_as_click_refuses_it(flag: str, tmp_path: Path) -> None:
    exe = build_native(WEB / "entrypoint.py", tmp_path)
    result = subprocess.run([str(exe), flag], capture_output=True, text=True, timeout=60, check=False)
    assert result.returncode == 2
    assert result.stderr.endswith(("is not a valid integer.\n", "requires an argument.\n"))


def test_the_host_and_port_of_the_guard_are_worked_out_when_the_server_starts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    exe, port = build_native(WEB / "entrypoint_environment.py", tmp_path), free_port()
    monkeypatch.setenv("HOST", HOST)
    monkeypatch.setenv("PORT", str(port))
    server = start([str(exe)], port, tmp_path / "server.log")
    try:
        reply = send(port, Request("GET", "/", [], None))
    finally:
        code, log = server.stop()
    assert (reply.status, reply.body, code, failures(log)) == (200, b'{"hello":"world"}', 0, [])
    monkeypatch.setenv("PORT", "70000")
    refused = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60, check=False)
    assert refused.returncode == 101
    assert "bind(): port must be 0-65535." in refused.stderr


def test_a_command_that_serves_nothing_ends_as_in_cpython(tmp_path: Path) -> None:
    program = WEB / "serve_from_command.py"
    needs(missing_modules(program.read_text()))
    exe = build_native(program, tmp_path)
    for option in ("--check", "--help", "--port=x", "--level=loud"):
        native, python = (
            subprocess.run([*command, option], capture_output=True, text=True, timeout=60, check=False)
            for command in ([str(exe)], [sys.executable, str(program)])
        )
        assert native.stdout == python.stdout
        if option == "--level=loud":
            assert (native.returncode, python.returncode) == (101, 1)
            assert "'loud'" in native.stderr
        else:
            assert (native.returncode, native.stderr) == (python.returncode, python.stderr)


def test_the_program_goes_on_after_a_server_that_a_command_started(tmp_path: Path) -> None:
    exe, port = build_native(WEB / "serve_from_command.py", tmp_path), free_port()
    for number, status in ((signal.SIGINT, 0), (signal.SIGTERM, -signal.SIGTERM)):
        server = start([str(exe), f"--port={port}", "--level=WARNING"], port, tmp_path / "server.log")
        try:
            reply = send(port, Request("POST", "/stock/pear", [], None))
        finally:
            code, log = server.stop(number)
        assert (reply.status, reply.body, code, failures(log)) == (200, b'{"pear":1}', status, [])
        assert log == "serving 2 names\n" + ("stopped with 4\n" if status == 0 else "")
    refused = subprocess.run([str(exe), "--port=70000"], capture_output=True, text=True, timeout=60, check=False)
    assert refused.returncode == 101
    assert "bind(): port must be 0-65535." in refused.stderr


def test_a_command_that_finds_its_port_in_use_ends_the_program_with_3(tmp_path: Path) -> None:
    exe = build_native(WEB / "serve_from_command.py", tmp_path)
    with socket.create_server((HOST, 0)) as held:
        code, lines = bind_failure([str(exe), f"--port={held.getsockname()[1]}"])
    assert (code, len(lines)) == (3, 1)


def test_serve_refuses_a_program_whose_guard_does_more() -> None:
    command = [sys.executable, "-m", "typethon.cli", "serve", str(WEB / "serve_from_command.py")]
    result = subprocess.run(command, capture_output=True, text=True, timeout=60, check=False)
    assert result.returncode != 0
    assert "typethon build" in result.stderr


GUARDED = """
import uvicorn
from fastapi import FastAPI


def title() -> str:
    print("made once")
    return "Shop"


def create_app(name: str, prefix: str = "/api") -> FastAPI:
    app = FastAPI(title=name)
    path = "root"

    @app.get("/")
    def root() -> dict[str, str]:
        return {"app": name, "path": path, "prefix": prefix}

    return app


def main() -> None:
    uvicorn.run(create_app(title(), prefix="/v1"), port=8128, log_level="warning")


if __name__ == "__main__":
    main()
"""


def test_the_guard_serves_an_app_that_a_function_makes(tmp_path: Path) -> None:
    program = tmp_path / "guarded.py"
    program.write_text(GUARDED)
    exe, port = build_native(program, tmp_path), free_port()
    server = start([str(exe), f"--port={port}"], port, tmp_path / "server.log")
    try:
        reply = send(port, Request("GET", "/", [], None))
    finally:
        code, log = server.stop()
    assert (reply.status, reply.body) == (200, b'{"app":"Shop","path":"root","prefix":"/v1"}')
    assert (code, failures(log), log.count("made once")) == (0, [], 1)


def test_serve_builds_and_runs_the_program(tmp_path: Path) -> None:
    port = free_port()
    command = [sys.executable, "-m", "typethon.cli", "serve", str(WEB / "entrypoint.py"), "--port", str(port)]
    server = start(command, port, tmp_path / "serve.log")
    try:
        reply = send(port, Request("GET", "/", [], None))
    finally:
        code, log = server.stop(signal.SIGTERM)
    assert (reply.status, reply.body, code) == (200, b'{"hello":"world"}', 0)
    assert "Application startup complete." in log
