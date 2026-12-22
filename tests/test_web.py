import re
import signal
import socket
import subprocess
import sys
from pathlib import Path

import pytest
from web_client import (
    HOST,
    Request,
    build_native,
    differences,
    failures,
    fastapi_command,
    free_port,
    load_requests,
    missing_modules,
    replies,
    send,
    start,
    start_fastapi,
    start_native,
)

WEB = Path(__file__).parent / "web"
PROGRAMS = sorted(WEB.glob("*.py"))
SKIPPED = "{} not installed: add fastapi, uvicorn and python-multipart to the dev dependencies to compare with CPython"


@pytest.mark.parametrize("program", PROGRAMS, ids=lambda p: p.stem)
def test_server_answers_as_fastapi_does(program: Path, tmp_path: Path) -> None:
    missing = missing_modules(program.read_text())
    if missing:
        pytest.skip(SKIPPED.format(", ".join(missing)))
    requests = load_requests(program)
    native = start_native(build_native(program, tmp_path), tmp_path / "native.log")
    try:
        got = replies(native, requests)
    finally:
        code, log = native.stop()
    reference = start_fastapi(program, tmp_path / "fastapi.log")
    try:
        want = replies(reference, requests)
    finally:
        reference.stop()
    problems = [d for r, g, w in zip(requests, got, want, strict=True) for d in differences(r, g, w)]
    assert problems == []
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


@pytest.mark.parametrize("flag", ["--port=x", "--port"])
def test_a_bad_command_line_is_refused_as_click_refuses_it(flag: str, tmp_path: Path) -> None:
    exe = build_native(WEB / "entrypoint.py", tmp_path)
    result = subprocess.run([str(exe), flag], capture_output=True, text=True, timeout=60, check=False)
    assert result.returncode == 2
    assert result.stderr.endswith(("is not a valid integer.\n", "requires an argument.\n"))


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
