from collections.abc import Mapping
from typing import Self

from _http import (
    BadStatusLine,
    CannotSendHeader,
    CannotSendRequest,
    HTTPException,
    HTTPMessage,
    HTTPResponse,
    ImproperConnectionState,
    IncompleteRead,
    InvalidURL,
    LineTooLong,
    NotConnected,
    RemoteDisconnected,
    ResponseNotReady,
    Turn,
    UnknownProtocol,
    answer_of,
    header_lines,
    status_line,
)
from _sockets import SocketFile, default_limit, limit_told
from http import HTTPStatus
from socket import IPPROTO_TCP, TCP_NODELAY, connected, socket
from ssl import SSLContext, create_default_context
from typethon import inout, own
from urllib.parse import urlsplit

__all__ = [
    "HTTPS_PORT",
    "HTTP_PORT",
    "BadStatusLine",
    "CannotSendHeader",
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
__lacks__ = {
    "error": "write `HTTPException`",
    "parse_headers": "read the headers of an answer as `response.headers`",
}

HTTP_PORT = 80
HTTPS_PORT = 443
IDLE = "Idle"
STARTED = "Request-started"
SENT = "Request-sent"
OMITTED = -1.5
SENDS_BODY = ("PATCH", "POST", "PUT")

responses: dict[int, str] = {status.value: status.phrase for status in HTTPStatus}


def check_place(text: str) -> None:
    for letter in text:
        if letter <= " " or letter == "\x7f":
            raise InvalidURL(f"URL can't contain control characters. {text!r} (found at least {letter!r})")


def check_method(method: str) -> None:
    for letter in method:
        if letter < " ":
            raise ValueError(f"method can't contain control characters. {method!r} (found at least {letter!r})")


def host_and_port(host: str, port: int | None, usual: int) -> tuple[str, int]:
    name = host
    number = usual if port is None else port
    colon = host.rfind(":")
    if port is None and colon > host.rfind("]"):
        name = host[:colon]
        given = host[colon + 1 :]
        try:
            number = int(given) if given else usual
        except ValueError:
            raise InvalidURL(f"nonnumeric port: '{given}'") from None
    if name.startswith("[") and name.endswith("]"):
        name = name[1:-1]
    return name, number


def without_zone(host: str) -> str:
    name, percent, _ = host.partition("%")
    return f"{name}]" if percent and name.startswith("[") else host


def host_line(url: str, host: str, port: int, usual: int) -> bytes:
    shown = without_zone(urlsplit(url).netloc) if url.startswith("http") else ""
    if not shown:
        shown = without_zone(host if host.startswith("[") else f"[{host}]") if ":" in host else host
        if port != usual:
            shown = f"{shown}:{port}"
    if not shown.isascii():
        raise NotImplementedError("typethon names a host in ASCII only; write the host in its `xn--` form")
    return field("Host", shown.encode())


def is_field_name(name: bytes) -> bool:
    if len(name) == 0 or name[0] in (9, 11, 12, 32):
        return False
    return b":" not in name and b"\r" not in name and b"\n" not in name


def is_field_value(value: bytes) -> bool:
    for at, byte in enumerate(value):
        after = value[at + 1] if at + 1 < len(value) else 0
        is_folded = after in (9, 32)
        if (byte == 10 and not is_folded) or (byte == 13 and not is_folded and after != 10):
            return False
    return True


def field(name: str, value: bytes) -> bytes:
    key = name.encode("ascii")
    if not is_field_name(key):
        raise ValueError(f"Invalid header name {key!r}")
    if not is_field_value(value):
        raise ValueError(f"Invalid header value {value!r}")
    return key + b": " + value


def latin_bytes(body: str) -> bytes:
    try:
        return body.encode("latin-1")
    except UnicodeEncodeError as error:
        said = repr(body[error.start : error.end])[:20]
        raise UnicodeEncodeError(
            error.encoding,
            body,
            error.start,
            error.end,
            f"Body ({said}) is not valid Latin-1. Use body.encode('utf-8') if you want to send it encoded in UTF-8.",
        ) from None


class HTTPConnection:
    default_port = HTTP_PORT
    host: str
    port: int
    timeout: float | None
    blocksize: int
    sock: socket | None

    def __init__(
        self,
        host: str,
        port: int | None = None,
        timeout: int | float | None = OMITTED,
        source_address: tuple[str, int] | None = None,
        blocksize: int = 8192,
    ) -> None:
        name, number = host_and_port(host, port, self.default_port)
        check_place(name)
        self.host = name
        self.port = number
        self.timeout = default_limit() if timeout == OMITTED else None if timeout is None else float(timeout)
        self.blocksize = blocksize
        self.sock = None
        self.__source: tuple[str, int] | None = source_address
        self.__state: str = IDLE
        self.__method: str = ""
        self.__lines: list[bytes] = []
        self.__turn: Turn | None = None
        self.__through: tuple[str, int] | None = None
        self.__asked: list[bytes] = []

    def set_tunnel(
        self: inout[Self], host: str, port: int | None = None, headers: dict[str, str] | None = None
    ) -> None:
        if self.sock is not None:
            raise RuntimeError("Can't set up tunnel for established connection")
        name, number = host_and_port(host, port, self.default_port)
        check_place(name)
        self.__through = (name, number)
        lines: list[bytes] = []
        is_named = False
        if headers is not None:
            for key, value in headers.items():
                is_named = is_named or key.lower() == "host"
                lines.append(field(key, value.encode("latin-1")))
        if not is_named:
            lines.append(field("Host", f"{bracketed(name)}:{number}".encode("ascii")))
        self.__asked = lines

    @inner
    def secured_as(self) -> str:
        through = self.__through
        return self.host if through is None else through[0]

    @inner
    def secured(self, made: own[socket]) -> socket:
        return made

    @inner
    def tunnelled(self, made: inout[socket]) -> None:
        through = self.__through
        if through is None:
            return
        first = f"CONNECT {bracketed(through[0])}:{through[1]} HTTP/1.1".encode("ascii")
        made.sendall(b"\r\n".join([first, *self.__asked]) + b"\r\n\r\n")
        reader: Cell[OpenFile] = cell(SocketFile(made.wire(), "r", -1))
        _, status, reason = status_line(reader)
        if status != 200:
            raise OSError(f"Tunnel connection failed: {status} {reason}")
        header_lines(reader)

    def connect(self: inout[Self]) -> None:
        made = connected((self.host, self.port), limit_told(self.timeout), self.__source)
        made.setsockopt(IPPROTO_TCP, TCP_NODELAY, 1)
        self.tunnelled(made)
        self.sock = self.secured(made)

    def close(self: inout[Self]) -> None:
        self.__state = IDLE
        self.sock = None
        turn = self.__turn
        self.__turn = None
        if turn is not None:
            turn.finish()

    @inner
    def leave(self: inout[Self]) -> None:
        self.sock = None

    def send(self: inout[Self], data: bytes | BinaryIO) -> None:
        if self.sock is None:
            self.connect()
        sock = self.sock
        if sock is None:
            raise NotConnected
        if isinstance(data, bytes):
            sock.sendall(data)
        else:
            source = data.stream()
            while len(part := source.at().read(self.blocksize)) > 0:
                sock.sendall(part)

    def putrequest(
        self: inout[Self], method: str, url: str, skip_host: bool = False, skip_accept_encoding: bool = False
    ) -> None:
        turn = self.__turn
        if turn is not None and turn.is_over:
            self.__turn = None
        if self.__state != IDLE:
            raise CannotSendRequest(self.__state)
        self.__state = STARTED
        check_method(method)
        self.__method = method
        place = url or "/"
        check_place(place)
        self.__lines = [f"{method} {place} HTTP/1.1".encode("ascii")]
        if not skip_host:
            through = self.__through
            host, port = (self.host, self.port) if through is None else through
            self.__lines.append(host_line(place, host, port, self.default_port))
        if not skip_accept_encoding:
            self.__lines.append(b"Accept-Encoding: identity")

    def putheader(self: inout[Self], header: str, *values: str | bytes | int) -> None:
        if self.__state != STARTED:
            raise CannotSendHeader
        said: list[bytes] = []
        for value in values:
            if isinstance(value, bytes):
                said.append(value)
            elif isinstance(value, int):
                said.append(str(value).encode())
            else:
                said.append(value.encode("latin-1"))
        self.__lines.append(field(header, b"\r\n\t".join(said)))

    def endheaders(
        self: inout[Self], message_body: str | bytes | BinaryIO | None = None, *, encode_chunked: bool = False
    ) -> None:
        if self.__state != STARTED:
            raise CannotSendHeader
        self.__state = SENT
        data = b"\r\n".join(self.__lines) + b"\r\n\r\n"
        self.__lines = []
        self.send(data)
        if message_body is None:
            return
        elif isinstance(message_body, str):
            self.sent(latin_bytes(message_body), encode_chunked)
        elif isinstance(message_body, bytes):
            self.sent(message_body, encode_chunked)
        else:
            source = message_body.stream()
            while len(part := source.at().read(self.blocksize)) > 0:
                self.sent(part, encode_chunked)
        if encode_chunked:
            self.send(b"0\r\n\r\n")

    @inner
    def sent(self: inout[Self], part: bytes, is_chunked: bool) -> None:
        if len(part) == 0:
            return
        self.send(f"{len(part):X}\r\n".encode() + part + b"\r\n" if is_chunked else part)

    def request(
        self: inout[Self],
        method: str,
        url: str,
        body: str | bytes | BinaryIO | None = None,
        headers: Mapping[str, str] = {},
        *,
        encode_chunked: bool = False,
    ) -> None:
        given = {name.lower() for name in headers}
        self.putrequest(method, url, "host" in given, "accept-encoding" in given)
        is_chunked = encode_chunked
        if "content-length" not in given and "transfer-encoding" not in given:
            is_chunked = False
            if body is None:
                if method.upper() in SENDS_BODY:
                    self.putheader("Content-Length", "0")
            elif isinstance(body, str):
                self.putheader("Content-Length", str(len(body)))
            elif isinstance(body, bytes):
                self.putheader("Content-Length", str(len(body)))
            else:
                is_chunked = True
                self.putheader("Transfer-Encoding", "chunked")
        for name, value in headers.items():
            self.putheader(name, value)
        self.endheaders(body, encode_chunked=is_chunked)

    def getresponse(self: inout[Self]) -> HTTPResponse:
        turn = self.__turn
        if turn is not None and turn.is_over:
            self.__turn = None
            turn = None
        if self.__state != SENT or turn is not None:
            raise ResponseNotReady(self.__state)
        sock = self.sock
        if sock is None:
            raise NotConnected
        now = Turn(cell(False))
        try:
            reader: Cell[OpenFile] = cell(SocketFile(sock.wire(), "r", -1))
            answer, ends = answer_of(reader, now, self.__method, "")
        except ConnectionError:
            self.close()
            raise
        self.__state = IDLE
        if ends:
            self.close()
        else:
            self.__turn = now
        return answer


def bracketed(host: str) -> str:
    return f"[{host}]" if ":" in host else host


class HTTPSConnection(HTTPConnection):
    default_port = HTTPS_PORT

    def __init__(
        self,
        host: str,
        port: int | None = None,
        *,
        timeout: int | float | None = OMITTED,
        source_address: tuple[str, int] | None = None,
        context: SSLContext | None = None,
        blocksize: int = 8192,
    ) -> None:
        name, number = host_and_port(host, port, self.default_port)
        super().__init__(name, number, timeout, source_address, blocksize)
        self.__context: SSLContext = create_default_context() if context is None else context

    @inner
    def secured(self, made: own[socket]) -> socket:
        return self.__context.wrap_socket(made, server_hostname=self.secured_as())
