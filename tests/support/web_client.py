import base64
import contextlib
import http.client
import importlib.util
import json
import re
import signal
import socket
import struct
import subprocess
import sys
import time
import urllib.parse
from dataclasses import dataclass, replace
from pathlib import Path
from typing import cast

import pytest
from support.native import build_program

from typethon.resolve.project import SCRIPT, script

HOST = "127.0.0.1"
READY_SECONDS = 120
STOP_SECONDS = 30
TIMEOUT = 20
SETTLE_SECONDS = 10
BODY_METHODS = ("POST", "PUT", "PATCH")
IGNORED_HEADERS = frozenset({"date", "server", "connection", "keep-alive"})
FAILURES = ("AddressSanitizer", "runtime error", "blocks still allocated", "panic", "Traceback")
LOGGED = "Exception in ASGI application\nTraceback (most recent call last):\n"
MULTIPART = ("python_multipart", "multipart")
PAGES = ("/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc")
FORM = "application/x-www-form-urlencoded"
SIGNED = re.compile(r"(=[A-Za-z0-9+/=]{4,})\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+(?=;)")


@dataclass(frozen=True)
class Request:
    method: str
    path: str
    headers: list[tuple[str, str]]
    body: bytes | None
    delay: float = 0.0
    jar: bool = False
    until: str = ""


@dataclass(frozen=True)
class Reply:
    status: int
    headers: list[tuple[str, str]]
    body: bytes
    cookie: str = ""
    fresh: tuple[str, ...] = ()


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
    forms = ["python-multipart"] if needs_forms and not any(map(available, MULTIPART)) else []
    signed = ["itsdangerous"] if "SessionMiddleware" in source and not available("itsdangerous") else []
    settings = ["pydantic-settings"] if "pydantic_settings" in source and not available("pydantic_settings") else []
    mail = "EmailStr" in source or "NameEmail" in source
    addresses = ["email-validator"] if mail and not available("email_validator") else []
    database = ["sqlmodel"] if "sqlmodel" in source and not available("sqlmodel") else []
    return missing + forms + signed + settings + addresses + database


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
    delay, jar = float(str(item.get("delay", 0))), bool(item.get("jar", False))
    return Request(str(item["method"]), str(item["path"]), headers, body, delay, jar, str(item.get("until", "")))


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
        fresh = tuple(v for n, v in response.getheaders() if n.lower() == "set-cookie")
        seen = [(n, SIGNED.sub(r"\1.STAMP.SIGNATURE", v)) for n, v in seen]
        return Reply(response.status, seen, response.read().replace(where.encode(), b"HOST"), "", fresh)
    except (OSError, http.client.HTTPException) as e:
        return Reply(0, [], type(e).__name__.encode())
    finally:
        connection.close()


def settled(port: int, request: Request) -> Reply:
    reply, deadline = send(port, request), time.monotonic() + SETTLE_SECONDS
    while request.until and reply.body != request.until.encode() and time.monotonic() < deadline:
        time.sleep(0.1)
        reply = send(port, replace(request, delay=0.0))
    return reply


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
    return build_program(program.read_text(), folder, program.stem, origin=script(program))


def start_native(exe: Path, log: Path, *options: str) -> Server:
    port = free_port()
    return start([str(exe), "--host", HOST, "--port", str(port), *options], port, log)


def fastapi_command(program: Path, port: int) -> list[str]:
    origin = script(program)
    app = f"{program.stem if origin.name == SCRIPT else origin.name}:app"
    command = [sys.executable, "-m", "uvicorn", app, "--app-dir", str(origin.root), "--host", HOST]
    return [*command, "--port", str(port), "--log-level", "warning", "--http", "h11", "--loop", "asyncio"]


def start_fastapi(program: Path, log: Path) -> Server:
    port = free_port()
    return start(fastapi_command(program, port), port, log)


def remember(jar: dict[str, str], fresh: tuple[str, ...]) -> None:
    for text in fresh:
        pair, _, rest = text.partition(";")
        name, _, value = pair.partition("=")
        if "1970" in rest or "max-age=0" in rest.lower():
            jar.pop(name.strip(), None)
        else:
            jar[name.strip()] = value.strip()


def replies(server: Server, requests: list[Request], given: list[str] | None = None) -> list[Reply]:
    jar: dict[str, str] = {}
    found: list[Reply] = []
    for i, request in enumerate(requests):
        cookie = "; ".join(f"{name}={value}" for name, value in jar.items()) if given is None else given[i]
        asked = replace(request, headers=[*request.headers, ("cookie", cookie)]) if request.jar and cookie else request
        reply = replace(settled(server.port, asked), cookie=cookie if request.jar else "")
        remember(jar, reply.fresh)
        found.append(reply)
    return found


def failures(log: str) -> list[str]:
    outside = log.replace(LOGGED, "")
    return [line for line in outside.splitlines() if any(word in line for word in FAILURES)]


SOCKET_KEY = base64.b64encode(b"typethon-socket!").decode()
SOCKET_MASK = b"\x12\x34\x56\x78"
SOCKET_IGNORED = frozenset({"date", "server", "connection", "upgrade", "content-length"})
TEXT, BINARY, CLOSE, PING, PONG = 1, 2, 8, 9, 10


@dataclass(frozen=True)
class Frame:
    opcode: int
    payload: bytes
    final: bool = True


@dataclass(frozen=True)
class Transcript:
    status: int
    headers: list[tuple[str, str]]
    frames: list[Frame]
    body: bytes = b""


def masked_frame(opcode: int, payload: bytes, final: bool = True) -> bytes:
    n = len(payload)
    size = bytes([0x80 | n]) if n < 126 else b"\xfe" + struct.pack(">H", n)
    body = bytes(b ^ SOCKET_MASK[i % 4] for i, b in enumerate(payload))
    return bytes([(0x80 if final else 0) | opcode]) + size + SOCKET_MASK + body


def close_payload(code: int | None, reason: str) -> bytes:
    return b"" if code is None else struct.pack(">H", code) + reason.encode()


def fragments(step: list[object]) -> bytes:
    first = masked_frame(TEXT if step[1] == "text" else BINARY, str(step[2]).encode(), final=False)
    return first + masked_frame(0, str(step[3]).encode())


def closing(step: list[object]) -> bytes:
    code = int(str(step[1])) if len(step) > 1 else None
    return masked_frame(CLOSE, close_payload(code, str(step[2]) if len(step) > 2 else ""))


def step_bytes(step: list[object]) -> bytes:
    text = str(step[1]) if len(step) > 1 else ""
    made = {
        "text": lambda: masked_frame(TEXT, text.encode()),
        "bytes": lambda: masked_frame(BINARY, base64.b64decode(text)),
        "ping": lambda: masked_frame(PING, text.encode()),
        "frag": lambda: fragments(step),
        "raw_hex": lambda: bytes.fromhex(text),
        "close": lambda: closing(step),
    }
    return made[str(step[0])]()


def read_exactly(connection: socket.socket, count: int) -> bytes:
    data = b""
    while len(data) < count:
        chunk = connection.recv(count - len(data))
        if not chunk:
            raise EOFError
        data += chunk
    return data


def read_frame(connection: socket.socket) -> Frame:
    first, second = read_exactly(connection, 2)
    size = second & 0x7F
    if size == 126:
        (size,) = struct.unpack(">H", read_exactly(connection, 2))
    elif size == 127:
        (size,) = struct.unpack(">Q", read_exactly(connection, 8))
    return Frame(first & 0x0F, read_exactly(connection, size), bool(first & 0x80))


def read_head(connection: socket.socket) -> bytes:
    data = b""
    while not data.endswith(b"\r\n\r\n"):
        data += read_exactly(connection, 1)
    return data


def parse_head(head: bytes) -> tuple[int, list[tuple[str, str]]]:
    lines = head.decode("latin-1").split("\r\n")
    pairs = [line.split(":", 1) for line in lines[1:] if ":" in line]
    return int(lines[0].split()[1]), [(n.strip().lower(), v.strip()) for n, v in pairs]


def read_frames(connection: socket.socket, answered: bool) -> list[Frame]:
    frames: list[Frame] = []
    try:
        while True:
            frames.append(read_frame(connection))
            if frames[-1].opcode == CLOSE:
                if not answered:
                    connection.sendall(masked_frame(CLOSE, frames[-1].payload[:2]))
                return frames
    except (EOFError, OSError):
        return frames


def socket_request(path: str, headers: dict[str, str]) -> bytes:
    host = [] if "host" in {name.lower() for name in headers} else ["Host: localhost"]
    lines = [f"GET {path} HTTP/1.1", *host, "Upgrade: websocket", "Connection: Upgrade"]
    lines += [f"Sec-WebSocket-Key: {SOCKET_KEY}", "Sec-WebSocket-Version: 13"]
    lines += [f"{name}: {value}" for name, value in headers.items()]
    return ("\r\n".join(lines) + "\r\n\r\n").encode()


def socket_session(port: int, item: dict[str, object]) -> Transcript:
    steps = cast(list[list[object]], item["send"])
    headers = cast(dict[str, str], item.get("headers", {}))
    with socket.create_connection((HOST, port), timeout=TIMEOUT) as connection:
        connection.sendall(socket_request(str(item["path"]), headers))
        status, seen = parse_head(read_head(connection))
        if status != 101:
            return Transcript(status, seen, [], read_remaining(connection))
        early: list[Frame] = []
        for step in steps:
            if step[0] == "read":
                early += [read_frame(connection) for _ in range(int(str(step[1])))]
            else:
                connection.sendall(step_bytes(step))
        return Transcript(status, seen, early + read_frames(connection, any(s[0] == "close" for s in steps)))


def read_remaining(connection: socket.socket) -> bytes:
    data = b""
    with contextlib.suppress(OSError):
        while chunk := connection.recv(4096):
            data += chunk
    return data


def load_sessions(program: Path) -> list[dict[str, object]]:
    return cast(list[dict[str, object]], json.loads(program.with_suffix(".ws.json").read_text()))


def socket_replies(server: Server, program: Path) -> list[Transcript]:
    return [socket_session(server.port, item) for item in load_sessions(program)]


def socket_headers(transcript: Transcript) -> list[tuple[str, str]]:
    return sorted(pair for pair in transcript.headers if pair[0] not in SOCKET_IGNORED)


def socket_differences(path: str, got: Transcript, want: Transcript) -> list[str]:
    found = [f"{path}: status {got.status}, FastAPI gives {want.status}"] if got.status != want.status else []
    if socket_headers(got) != socket_headers(want):
        found.append(f"{path}: headers {socket_headers(got)}, FastAPI gives {socket_headers(want)}")
    if got.frames != want.frames or got.body != want.body:
        found.append(f"{path}: frames {got.frames}, FastAPI gives {want.frames}")
    return found


SKIPPED = "{} not installed: add fastapi, uvicorn and python-multipart to the dev dependencies to compare with CPython"


def needs(missing: list[str]) -> None:
    if missing:
        pytest.skip(SKIPPED.format(", ".join(missing)))
