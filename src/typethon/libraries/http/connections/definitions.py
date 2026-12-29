from __future__ import annotations

from collections.abc import Callable
from typing import Final, Self

from typethon import inout, own
from typethon.libraries.http.definitions import (
    BadStatusLine,
    CannotSendRequest,
    HTTPException,
    HTTPMessage,
    HTTPResponse,
    HTTPStatus,
    ImproperConnectionState,
    InvalidURL,
    NotConnected,
    RemoteDisconnected,
    ResponseNotReady,
    UnknownProtocol,
    header_pairs,
    read_size,
    responses,
)
from typethon.libraries.socket.definitions import (
    IPPROTO_TCP,
    OMITTED,
    TCP_NODELAY,
    ascii_host,
    create_connection,
    socket,
)
from typethon.libraries.ssl.definitions import SSLContext, create_default_context
from typethon.libraries.urllib_parse.definitions import urlsplit

HTTP_PORT: Final = 80
HTTPS_PORT: Final = 443
IDLE: Final = "Idle"
STARTED: Final = "Request-started"
SENT: Final = "Request-sent"
LONGEST_FIELD: Final = 65536
MOST_FIELDS: Final = 100
UNKNOWN: Final = -1
ENDLESS: Final = 1 << 62


def wire_number(text: str, base: int) -> int:
    try:
        return int(text, base)
    except OverflowError:
        return UNKNOWN if text.lstrip().startswith("-") else ENDLESS


def missing_text(partial: bytes, expected: int | None) -> str:
    more = "" if expected is None else f", {expected} more expected"
    return f"IncompleteRead({len(partial)} bytes read{more})"


class IncompleteRead(HTTPException):
    def __init__(self, partial: bytes, expected: int | None = None) -> None:
        super().__init__(missing_text(partial, expected))
        self.ttw__args_form = f"({partial!r},)"
        self.partial: bytes = partial
        self.expected: int | None = expected

    def __repr__(self) -> str:
        return missing_text(self.partial, self.expected)


class LineTooLong(HTTPException):
    pass


class Unread:
    def __init__(self, number: int, mark: int) -> None:
        self.number: int = number
        self.mark: int = mark

    def __del__(self) -> None:
        ttw__native_socket_close(self.mark)


class WireBody:
    def __init__(self, number: int, mark: int) -> None:
        self.number: int = number
        self.mark: int = mark
        self.head: bool = False
        self.chunked: bool = False
        self.chunk: int = UNKNOWN
        self.left: int = UNKNOWN
        self.ended: bool = False
        self.shut: bool = False

    def __del__(self) -> None:
        ttw__native_socket_close(self.number)

    def finish(self: inout[Self]) -> None:
        self.ended = True
        ttw__native_socket_close(self.number)
        ttw__native_socket_close(self.mark)

    def is_open(self) -> bool:
        return ttw__native_socket_fd(self.number) >= 0

    def is_shut(self) -> bool:
        return self.shut or not (self.ended or self.is_open())

    def field_line(self, kind: str) -> bytes:
        line = ttw__native_socket_take(self.number, LONGEST_FIELD + 1, True)
        if len(line) > LONGEST_FIELD:
            raise LineTooLong(f"got more than {LONGEST_FIELD} bytes when reading {kind}")
        return line

    def status_line(self) -> tuple[str, int, str]:
        line = self.field_line("status line").decode("latin-1")
        if line == "":
            raise RemoteDisconnected("Remote end closed connection without response")
        parts = line.split(None, 2)
        if len(parts) < 2 or not parts[0].startswith("HTTP/"):
            raise BadStatusLine(line)
        status = 0
        try:
            status = wire_number(parts[1], 10)
        except ValueError:
            raise BadStatusLine(line) from None
        if status < 100 or status > 999:
            raise BadStatusLine(line)
        return parts[0], status, parts[2].strip() if len(parts) > 2 else ""

    def header_lines(self) -> list[str]:
        found: list[str] = []
        while True:
            line = self.field_line("header line")
            if len(found) >= MOST_FIELDS:
                raise HTTPException(f"got more than {MOST_FIELDS} headers")
            if line in (b"\r\n", b"\n", b""):
                return found
            found.append(line.decode("latin-1"))

    def skip_trailers(self) -> None:
        count = 0
        while self.field_line("trailer line") not in (b"\r\n", b"\n", b""):
            count += 1
            if count > MOST_FIELDS:
                raise HTTPException(f"got more than {MOST_FIELDS} trailers")

    def exactly(self, size: int) -> bytes:
        data = ttw__native_socket_take(self.number, size, False)
        if len(data) < size:
            raise IncompleteRead(data, size - len(data))
        return data

    def next_chunk(self: inout[Self]) -> int:
        if self.chunk > 0:
            return self.chunk
        if self.chunk == 0:
            self.exactly(2)
        text = self.field_line("chunk size").partition(b";")[0].decode("latin-1")
        size = 0
        try:
            size = wire_number(text, 16)
        except ValueError:
            self.finish()
            raise IncompleteRead(b"") from None
        if read_size(size) == UNKNOWN:
            size = ENDLESS
        if size == 0:
            self.skip_trailers()
            self.finish()
            size = UNKNOWN
        self.chunk = size
        return size

    def chunks(self: inout[Self], most: int) -> bytes:
        found: list[bytes] = []
        wanted = most
        try:
            while True:
                left = self.next_chunk()
                if left < 0:
                    break
                size = min(left, wanted)
                found.append(self.exactly(read_size(size)))
                self.chunk = left - size
                wanted -= size
                if wanted == 0:
                    break
        except IncompleteRead as e:
            raise IncompleteRead(b"".join(found)) from e
        return b"".join(found)

    def line_chunk(self: inout[Self]) -> int:
        try:
            return self.next_chunk()
        except IncompleteRead as e:
            if self.is_open():
                raise IncompleteRead(b"") from e
        return UNKNOWN

    def chunked_line(self: inout[Self], most: int) -> bytes:
        found: list[bytes] = []
        size = 0
        while most < 0 or size < most:
            left = self.line_chunk()
            if left < 0:
                break
            part = ttw__native_socket_take(self.number, left if most < 0 else min(left, most - size), True)
            if part == b"":
                raise IncompleteRead(b"")
            self.chunk = left - len(part)
            size += len(part)
            ends = part.endswith(b"\n")
            found.append(part)
            if ends:
                break
        return b"".join(found)

    def whole(self: inout[Self]) -> bytes:
        data = ttw__native_socket_take(self.number, self.left, False)
        missing = self.left - len(data)
        self.finish()
        if missing > 0:
            raise IncompleteRead(data, missing)
        self.left = min(self.left, 0)
        return data

    def part(self: inout[Self], size: int, by_line: bool) -> bytes:
        clipped = self.left >= 0 and (size > self.left or (by_line and size < 0))
        most = self.left if clipped else size
        data = ttw__native_socket_take(self.number, most if by_line else read_size(most), by_line)
        if data == b"" and most != 0:
            self.finish()
        elif self.left >= 0:
            self.left -= len(data)
            if self.left == 0:
                self.finish()
        return data

    def step(self: inout[Self], act: str, size: int) -> bytes:
        if act == "close":
            self.finish()
            self.shut = True
        if act in ("close", "look") or not self.is_open() or (self.head and act == "line"):
            return b""
        if self.chunked:
            return self.chunked_line(size) if act == "line" else self.chunks(ENDLESS if act == "all" else size)
        if act == "all" or (self.head and act == "read"):
            return self.whole()
        return self.part(size, act == "line")


def wire_steps(wire: own[WireBody]) -> Callable[[str, int], tuple[bytes, int, bool]]:
    body = wire

    def step(act: str, size: int) -> tuple[bytes, int, bool]:
        taken = body.step(act, size)
        return taken, body.left, body.is_shut()

    return step


def last_status(wire: WireBody) -> tuple[str, int, str]:
    count = 1
    found = wire.status_line()
    while found[1] == 100:
        wire.header_lines()
        if count == MOST_FIELDS:
            raise HTTPException(f"got more than {MOST_FIELDS} interim responses")
        found = wire.status_line()
        count += 1
    return found


def will_close(headers: HTTPMessage, old: bool) -> bool:
    kept = headers.ttw__get__text("connection", "").lower()
    if not old:
        return "close" in kept
    if headers.ttw__get__text("keep-alive", "") != "" or "keep-alive" in kept:
        return False
    return "keep-alive" not in headers.ttw__get__text("proxy-connection", "").lower()


def body_length(headers: HTTPMessage, status: int, method: str) -> int:
    if status in (204, 304) or status < 200 or method == "HEAD":
        return 0
    given = headers.ttw__get__text("content-length", "")
    if given == "" or headers.ttw__get__text("transfer-encoding", "").lower() == "chunked":
        return UNKNOWN
    try:
        return max(wire_number(given, 10), UNKNOWN)
    except ValueError:
        return UNKNOWN


def read_answer(wire: own[WireBody], method: str) -> tuple[HTTPResponse, bool]:
    version, status, reason = last_status(wire)
    old = version in ("HTTP/1.0", "HTTP/0.9")
    if not old and not version.startswith("HTTP/1."):
        raise UnknownProtocol(version)
    headers = HTTPMessage(ttw__held=header_pairs(wire.header_lines()))
    chunked = headers.ttw__get__text("transfer-encoding", "").lower() == "chunked"
    left = body_length(headers, status, method)
    closes = will_close(headers, old) or (left < 0 and not chunked)
    wire.head = method == "HEAD"
    wire.chunked = chunked and not wire.head
    wire.left = left
    answer = HTTPResponse(
        ttw__status=status,
        ttw__reason=reason,
        ttw__headers=headers,
        ttw__content=b"",
        ttw__url="",
        ttw__sized=left >= 0,
    )
    answer.ttw__steps = wire_steps(wire)
    return answer, closes


def check_place(text: str) -> None:
    for c in text:
        if c <= " " or c == "\x7f":
            raise InvalidURL(f"URL can't contain control characters. {text!r} (found at least {c!r})")


def check_method(method: str) -> None:
    for c in method:
        if c < " ":
            raise ValueError(f"method can't contain control characters. {method!r} (found at least {c!r})")


def host_and_port(host: str, port: int | None, usual: int) -> tuple[str, int]:
    name = host
    number = usual if port is None else port
    colon = host.rfind(":")
    if port is None and colon > host.rfind("]"):
        name = host[:colon]
        given = host[colon + 1 :]
        try:
            number = usual if given == "" else int(given)
        except ValueError:
            raise InvalidURL(f"nonnumeric port: '{given}'") from None
    if name.startswith("[") and name.endswith("]"):
        name = name[1:-1]
    return name, number


def without_zone(host: str) -> str:
    name, percent, _ = host.partition("%")
    if percent == "":
        return host
    if not name.startswith("["):
        raise AssertionError(f"{name.encode()!r}")
    return f"{name}]"


def host_line(url: str, host: str, port: int, usual: int) -> bytes:
    shown = urlsplit(url).netloc if url.startswith("http") else ""
    if shown != "":
        shown = without_zone(shown)
    else:
        shown = without_zone(host if host.startswith("[") else f"[{host}]") if ":" in host else host
        if port != usual:
            shown = f"{shown}:{port}"
    return field("Host", ascii_host(shown))


def is_field_name(name: bytes) -> bool:
    if name == b"" or name[0] in (9, 11, 12, 32):
        return False
    return b":" not in name and b"\r" not in name and b"\n" not in name


def is_field_value(value: bytes) -> bool:
    for i, c in enumerate(value):
        after = value[i + 1] if i + 1 < len(value) else 0
        folded = after in (9, 32)
        if (c == 10 and not folded) or (c == 13 and not folded and after != 10):
            return False
    return True


def field(name: str, value: str) -> bytes:
    key = name.encode("ascii")
    if not is_field_name(key):
        raise ValueError(f"Invalid header name {key!r}")
    said = value.encode("latin-1")
    if not is_field_value(said):
        raise ValueError(f"Invalid header value {said!r}")
    return key + b": " + said


def body_size(body: str | bytes | None, method: str) -> int:
    if body is None:
        return 0 if method.upper() in ("PATCH", "POST", "PUT") else UNKNOWN
    if isinstance(body, str):
        return len(body)
    return len(body)


def outside_latin(body: str) -> str:
    found = ""
    for c in body:
        if ord(c) > 255:
            found += c
        elif found != "":
            break
    return repr(found)[:20]


def latin_bytes(body: str) -> bytes:
    said = ""
    try:
        return body.encode("latin-1")
    except UnicodeEncodeError as e:
        said = str(e).partition(": ordinal")[0]
    raise UnicodeEncodeError(
        f"{said}: Body ({outside_latin(body)}) is not valid Latin-1. "
        "Use body.encode('utf-8') if you want to send it encoded in UTF-8."
    )


def body_bytes(body: str | bytes | None) -> bytes:
    if body is None:
        return b""
    if isinstance(body, str):
        return latin_bytes(body)
    return body


def kept_context(context: SSLContext | None) -> SSLContext:
    made = create_default_context()
    if context is not None:
        made.ttw__names = context.ttw__names
        made.ttw__mode = context.ttw__mode
    return made


class HTTPConnection:
    default_port = 80

    def __init__(
        self, host: str, port: int | None = None, timeout: int | float | None = OMITTED, *, blocksize: int = 8192
    ) -> None:
        name, number = host_and_port(host, port, self.default_port)
        check_place(name)
        self.host: str = name
        self.port: int = number
        self.timeout: int | float | None = timeout
        self.blocksize: int = blocksize
        self.sock: socket | None = None
        self.ttw__state: str = IDLE
        self.ttw__method: str = ""
        self.ttw__pending: Unread = Unread(0, 0)

    def connect(self: inout[Self]) -> None:
        made = create_connection((self.host, self.port), self.timeout)
        made.setsockopt(IPPROTO_TCP, TCP_NODELAY, 1)
        self.sock = made

    def close(self: inout[Self]) -> None:
        self.ttw__state = IDLE
        self.sock = None
        ttw__native_socket_close(self.ttw__pending.number)
        self.ttw__pending = Unread(0, 0)

    def send(self: inout[Self], data: bytes) -> None:
        if self.sock is None:
            self.connect()
        if self.sock is not None:
            self.sock.sendall(data)

    def request(
        self: inout[Self], method: str, url: str, body: str | bytes | None = None, headers: dict[str, str] = {}
    ) -> None:
        if self.ttw__state != IDLE:
            raise CannotSendRequest(self.ttw__state)
        self.ttw__state = STARTED
        check_method(method)
        self.ttw__method = method
        place = "/" if url == "" else url
        check_place(place)
        given = {name.lower() for name in headers}
        lines = [f"{method} {place} HTTP/1.1".encode("ascii")]
        if "host" not in given:
            lines.append(host_line(place, self.host, self.port, self.default_port))
        if "accept-encoding" not in given:
            lines.append(b"Accept-Encoding: identity")
        size = body_size(body, method)
        if size >= 0 and "content-length" not in given and "transfer-encoding" not in given:
            lines.append(f"Content-Length: {size}".encode("ascii"))
        for name, value in headers.items():
            lines.append(field(name, value))
        data = body_bytes(body)
        self.ttw__state = SENT
        self.send(b"\r\n".join(lines) + b"\r\n\r\n")
        if data != b"":
            self.send(data)

    def ttw__shared_number(self) -> int:
        if self.sock is None:
            raise AttributeError("'NoneType' object has no attribute 'makefile'")
        return ttw__native_socket_share(self.sock.ttw__number)

    def getresponse(self: inout[Self]) -> HTTPResponse:
        if self.ttw__state != SENT or ttw__native_socket_fd(self.ttw__pending.mark) >= 0:
            raise ResponseNotReady(self.ttw__state)
        pending = Unread(self.ttw__shared_number(), self.ttw__shared_number())
        try:
            answer, closes = read_answer(WireBody(pending.number, pending.mark), self.ttw__method)
        except ConnectionError:
            self.close()
            raise
        self.ttw__state = IDLE
        if closes:
            self.close()
        else:
            self.ttw__pending = pending
        return answer


class HTTPSConnection(HTTPConnection):
    default_port = 443

    def __init__(
        self,
        host: str,
        port: int | None = None,
        *,
        timeout: int | float | None = OMITTED,
        context: SSLContext | None = None,
        blocksize: int = 8192,
    ) -> None:
        name, number = host_and_port(host, port, self.default_port)
        super().__init__(name, number, timeout, blocksize=blocksize)
        self.ttw__context: SSLContext = kept_context(context)

    def connect(self: inout[Self]) -> None:
        super().connect()
        if self.sock is not None:
            wrapped = self.ttw__context.wrap_socket(self.sock, server_hostname=self.host)
            self.sock = wrapped


__all__ = [
    "HTTPS_PORT",
    "HTTP_PORT",
    "BadStatusLine",
    "CannotSendRequest",
    "HTTPConnection",
    "HTTPException",
    "HTTPMessage",
    "HTTPResponse",
    "HTTPSConnection",
    "HTTPStatus",
    "ImproperConnectionState",
    "IncompleteRead",
    "InvalidURL",
    "LineTooLong",
    "NotConnected",
    "RemoteDisconnected",
    "ResponseNotReady",
    "UnknownProtocol",
    "responses",
]
