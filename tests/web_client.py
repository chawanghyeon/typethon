import base64
import http.client
import importlib.util
import json
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from typethon import driver

HOST = "127.0.0.1"
READY_SECONDS = 120
STOP_SECONDS = 30
TIMEOUT = 20
BODY_METHODS = ("POST", "PUT", "PATCH")
IGNORED_HEADERS = frozenset({"date", "server", "connection", "keep-alive"})
FAILURES = ("AddressSanitizer", "runtime error", "blocks still allocated", "panic")
MULTIPART = ("python_multipart", "multipart")
PAGES = ("/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc")
FORM = "application/x-www-form-urlencoded"


@dataclass(frozen=True)
class Request:
    method: str
    path: str
    headers: list[tuple[str, str]]
    body: bytes | None
    delay: float = 0.0


@dataclass(frozen=True)
class Reply:
    status: int
    headers: list[tuple[str, str]]
    body: bytes


@dataclass
class Server:
    process: subprocess.Popen[bytes]
    port: int
    log: Path

    def stop(self, number: signal.Signals = signal.SIGINT) -> tuple[int, str]:
        self.process.send_signal(number)
        try:
            code = self.process.wait(timeout=STOP_SECONDS)
        except subprocess.TimeoutExpired:
            self.process.kill()
            code = self.process.wait()
        return code, self.log.read_text(errors="replace")


def available(module: str) -> bool:
    return importlib.util.find_spec(module) is not None


def missing_modules(source: str) -> list[str]:
    missing = [name for name in ("fastapi", "uvicorn") if not available(name)]
    needs_forms = "Form(" in source or "File(" in source or "UploadFile" in source
    return missing + (["python-multipart"] if needs_forms and not any(map(available, MULTIPART)) else [])


def header_pairs(headers: dict[str, str | list[str]]) -> list[tuple[str, str]]:
    return [(name, v) for name, values in headers.items() for v in ([values] if isinstance(values, str) else values)]


def encoded_body(item: dict[str, object]) -> tuple[bytes | None, str | None]:
    if "json" in item:
        return json.dumps(item["json"], separators=(",", ":")).encode(), "application/json"
    if "form" in item:
        return urllib.parse.urlencode(cast(dict[str, str], item["form"])).encode(), FORM
    if "body_b64" in item:
        return base64.b64decode(str(item["body_b64"])), None
    return (str(item["body"]).encode(), None) if "body" in item else (None, None)


def parse_request(item: dict[str, object]) -> Request:
    headers = header_pairs(cast(dict[str, str | list[str]], item.get("headers", {})))
    body, kind = encoded_body(item)
    if kind is not None and "content-type" not in {name.lower() for name, _ in headers}:
        headers.append(("content-type", kind))
    return Request(str(item["method"]), str(item["path"]), headers, body, float(str(item.get("delay", 0))))


def load_requests(program: Path) -> list[Request]:
    given = [parse_request(item) for item in json.loads(program.with_suffix(".http.json").read_text())]
    asked = {r.path for r in given if r.method == "GET"}
    return [*given, *(Request("GET", path, [], None) for path in PAGES if path not in asked)]


def send(port: int, request: Request) -> Reply:
    names = {name.lower() for name, _ in request.headers}
    headers = list(request.headers)
    if (request.body is not None or request.method in BODY_METHODS) and "content-length" not in names:
        headers.append(("content-length", str(len(request.body or b""))))
    time.sleep(request.delay)
    connection = http.client.HTTPConnection(HOST, port, timeout=TIMEOUT)
    try:
        connection.putrequest(request.method, request.path, skip_host="host" in names, skip_accept_encoding=True)
        for name, value in headers:
            connection.putheader(name, value.encode())
        connection.endheaders(request.body)
        response = connection.getresponse()
        where = f"{HOST}:{port}"
        seen = [(n.lower(), v.replace(where, "HOST")) for n, v in response.getheaders()]
        seen = [(n, re.sub(r"expires=[^;]*GMT", "expires=DATE", v)) for n, v in seen]
        return Reply(response.status, seen, response.read().replace(where.encode(), b"HOST"))
    except (OSError, http.client.HTTPException) as e:
        return Reply(0, [], type(e).__name__.encode())
    finally:
        connection.close()


def normalized(headers: list[tuple[str, str]]) -> list[tuple[str, str]]:
    kept = [(name, value) for name, value in headers if name not in IGNORED_HEADERS]
    sets = [(n, ", ".join(sorted(part.strip() for part in v.split(",")))) if n == "allow" else (n, v) for n, v in kept]
    return sorted(sets, key=lambda pair: pair[0])


def differences(request: Request, got: Reply, want: Reply) -> list[str]:
    label = f"{request.method} {request.path}"
    found: list[str] = []
    if got.status != want.status:
        found.append(f"{label}: status {got.status}, FastAPI gives {want.status}")
    if got.body != want.body:
        found.append(f"{label}: body {got.body!r}, FastAPI gives {want.body!r}")
    if normalized(got.headers) != normalized(want.headers):
        found.append(f"{label}: headers {normalized(got.headers)}, FastAPI gives {normalized(want.headers)}")
    return found


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind((HOST, 0))
        return probe.getsockname()[1]


def listening(server: Server) -> bool:
    try:
        socket.create_connection((HOST, server.port), timeout=0.5).close()
    except OSError:
        return False
    return True


def start(command: list[str], port: int, log: Path, seconds: int = READY_SECONDS) -> Server:
    with log.open("wb") as sink:
        process = subprocess.Popen(command, stdout=sink, stderr=sink)
    server = Server(process, port, log)
    deadline = time.monotonic() + seconds
    while not listening(server):
        if process.poll() is not None or time.monotonic() > deadline:
            process.kill()
            output = log.read_text(errors="replace")
            raise AssertionError(f"{command[0]} did not start listening on port {port}:\n{output}")
        time.sleep(0.05)
    return server


def build_native(program: Path, folder: Path) -> Path:
    exe = folder / program.stem
    driver.build(program.read_text(), exe, sanitize=True, count_allocs=True)
    return exe


def start_native(exe: Path, log: Path) -> Server:
    port = free_port()
    return start([str(exe), "--host", HOST, "--port", str(port)], port, log)


def fastapi_command(program: Path, port: int) -> list[str]:
    app = f"{program.stem}:app"
    command = [sys.executable, "-m", "uvicorn", app, "--app-dir", str(program.parent), "--host", HOST]
    return [*command, "--port", str(port), "--log-level", "warning"]


def start_fastapi(program: Path, log: Path) -> Server:
    port = free_port()
    return start(fastapi_command(program, port), port, log)


def replies(server: Server, requests: list[Request]) -> list[Reply]:
    return [send(server.port, request) for request in requests]


def failures(log: str) -> list[str]:
    return [line for line in log.splitlines() if any(word in line for word in FAILURES)]
