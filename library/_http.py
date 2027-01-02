from collections.abc import Iterator
from typing import Self

from _headers import charset_in
from _sockets import Wire
from typethon import borrow, inout, own

__all__ = [
    "BadStatusLine",
    "Body",
    "CannotSendHeader",
    "CannotSendRequest",
    "HTTPException",
    "HTTPMessage",
    "HTTPResponse",
    "ImproperConnectionState",
    "IncompleteRead",
    "InvalidURL",
    "LineTooLong",
    "NotConnected",
    "RemoteDisconnected",
    "ResponseNotReady",
    "Turn",
    "UnknownProtocol",
    "answer_of",
    "empty_answer",
    "header_lines",
    "message_of",
    "status_line",
]

LONGEST = 65536
MOST = 100
PIECE = 65536
ENDLESS = 1 << 62


class HTTPException(Exception):
    pass


class NotConnected(HTTPException):
    pass


class InvalidURL(HTTPException):
    pass


class UnknownProtocol(HTTPException):
    pass


class ImproperConnectionState(HTTPException):
    pass


class CannotSendRequest(ImproperConnectionState):
    pass


class CannotSendHeader(ImproperConnectionState):
    pass


class ResponseNotReady(ImproperConnectionState):
    pass


class BadStatusLine(HTTPException):
    line: str

    def __init__(self, line: str) -> None:
        super().__init__(line or repr(line))
        self.line = line or repr(line)


class LineTooLong(HTTPException):
    def __init__(self, line_type: str) -> None:
        super().__init__(f"got more than {LONGEST} bytes when reading {line_type}")


class RemoteDisconnected(ConnectionResetError, BadStatusLine):
    line: str

    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.line = text


class IncompleteRead(HTTPException):
    partial: bytes
    expected: int | None

    def __init__(self, partial: bytes, expected: int | None = None) -> None:
        super().__init__(partial)
        self.partial = partial
        self.expected = expected

    def __repr__(self) -> str:
        more = "" if self.expected is None else f", {self.expected} more expected"
        return f"IncompleteRead({len(self.partial)} bytes read{more})"

    def __str__(self) -> str:
        return repr(self)


class HTTPMessage:
    def __init__(self, pairs: own[list[tuple[str, str]]]) -> None:
        self.__pairs: list[tuple[str, str]] = pairs

    def add_header(self: inout[Self], _name: str, _value: str) -> None:
        self.__pairs.append((_name, _value))

    def __setitem__(self: inout[Self], name: str, val: str) -> None:
        self.__pairs.append((name, val))

    @inner
    def first(self, name: str) -> str | None:
        wanted = name.lower()
        return next((value for key, value in self.__pairs if key.lower() == wanted), None)

    @inner
    def told(self, name: str) -> str:
        return self.first(name) or ""

    def get(self, name: str) -> str | None:
        return self.first(name)

    def get__2[D](self, name: str, failobj: own[D]) -> str | D:
        found = self.first(name)
        if found is None:
            return failobj
        return found

    def get_all(self, name: str) -> list[str] | None:
        wanted = name.lower()
        return [value for key, value in self.__pairs if key.lower() == wanted] or None

    def get_all__2(self, name: str, failobj: own[list[str]]) -> list[str]:
        found = self.get_all(name)
        return failobj if found is None else found

    def get_content_type(self) -> str:
        kind = self.told("Content-Type").partition(";")[0].strip().lower()
        return kind if kind.count("/") == 1 else "text/plain"

    def get_content_maintype(self) -> str:
        return self.get_content_type().partition("/")[0]

    def get_content_subtype(self) -> str:
        return self.get_content_type().partition("/")[2]

    def get_content_charset(self) -> str | None:
        return charset_in(self.told("Content-Type"))

    def get_content_charset__1[D](self, failobj: own[D]) -> str | D:
        found = charset_in(self.told("Content-Type"))
        if found is None:
            return failobj
        return found

    def keys(self) -> list[str]:
        return [key for key, _ in self.__pairs]

    def values(self) -> list[str]:
        return [value for _, value in self.__pairs]

    def items(self) -> list[tuple[str, str]]:
        return [(key, value) for key, value in self.__pairs]

    def __getitem__(self, name: str) -> str | None:
        return self.first(name)

    def __contains__(self, name: str) -> bool:
        return self.first(name) is not None

    def __iter__(self) -> Iterator[str]:
        for key, _ in self.__pairs:
            yield key

    def __len__(self) -> int:
        return len(self.__pairs)

    def __repr__(self) -> str:
        return "<http.client.HTTPMessage object>"

    def as_string(self) -> str:
        return str(self)

    def __str__(self) -> str:
        return "".join([f"{key}: {value}\n" for key, value in self.__pairs]) + "\n"


def line_of(reader: Cell[OpenFile], kind: str) -> bytes:
    line = reader.at().readline(LONGEST + 1)
    if len(line) > LONGEST:
        raise LineTooLong(kind)
    return line


def is_end(line: bytes) -> bool:
    return line == b"\r\n" or line == b"\n" or len(line) == 0


def header_lines(reader: Cell[OpenFile]) -> list[str]:
    found: list[str] = []
    while True:
        line = line_of(reader, "header line")
        if len(found) >= MOST:
            raise HTTPException(f"got more than {MOST} headers")
        if is_end(line):
            return found
        found.append(line.decode("latin-1"))


def is_field_name(text: str) -> bool:
    return text != "" and all("!" <= letter <= "~" for letter in text)


def HTTPMessage__0() -> HTTPMessage:
    return HTTPMessage([])


def message_of(lines: list[str]) -> HTTPMessage:
    found: list[tuple[str, str]] = []
    is_kept = False
    for line in lines:
        if line[0] in " \t":
            if is_kept:
                key, value = found.pop()
                found.append((key, value + line))
            continue
        is_kept = line[0] != ":" and not line.startswith("From ")
        if not is_kept:
            continue
        name, colon, rest = line.partition(":")
        if not colon or not is_field_name(name):
            break
        found.append((name, rest.lstrip(" \t")))
    return HTTPMessage([(name, text.rstrip("\r\n")) for name, text in found])


def number_in(text: str, base: int) -> int:
    try:
        return int(text, base)
    except OverflowError:
        return -1 if text.lstrip().startswith("-") else ENDLESS


def status_line(reader: Cell[OpenFile]) -> tuple[str, int, str]:
    line = line_of(reader, "status line").decode("latin-1")
    if not line:
        raise RemoteDisconnected("Remote end closed connection without response")
    parts = line.split(None, 2)
    if len(parts) < 2 or not parts[0].startswith("HTTP/"):
        raise BadStatusLine(line)
    try:
        status = number_in(parts[1], 10)
    except ValueError:
        raise BadStatusLine(line) from None
    if status < 100 or status > 999:
        raise BadStatusLine(line)
    return parts[0], status, parts[2].strip() if len(parts) > 2 else ""


@handle
class Turn:
    def __init__(self, over: Cell[bool]) -> None:
        self.__over: Cell[bool] = over

    @property
    def is_over(self) -> bool:
        return self.__over.at()

    def finish(self) -> None:
        raw_put(self.__over.spot, 0, True)


def whole_of(reader: Cell[OpenFile], count: int) -> bytes:
    if count < -1:
        raise ValueError("read length must be non-negative or -1")
    if count == -1:
        raise IncompleteRead(reader.at().all())
    found = reader.at().read(count)
    if len(found) < count:
        raise IncompleteRead(found, count - len(found))
    return found


class Body(OpenFile):
    def __init__(self, reader: Cell[OpenFile] | None, turn: Turn) -> None:
        super().__init__(None, "r", -1, False)
        self.is_closed = False
        self.reader: Cell[OpenFile] | None = reader
        self.turn: Turn = turn
        self.is_head: bool = False
        self.is_chunked: bool = False
        self.piece: int | None = None
        self.left: int = -1

    def finish(self: inout[Self]) -> None:
        self.reader = None
        self.turn.finish()

    def source(self) -> Cell[OpenFile] | None:
        return None if self.turn.is_over else self.reader

    def told_piece(self: inout[Self], reader: Cell[OpenFile]) -> int:
        text = line_of(reader, "chunk size").partition(b";")[0].decode("latin-1")
        try:
            return number_in(text, 16)
        except ValueError:
            self.finish()
            raise IncompleteRead(b"") from None

    def next_piece(self: inout[Self], reader: Cell[OpenFile]) -> int | None:
        known = self.piece
        if known is not None:
            if known != 0:
                return known
            whole_of(reader, 2)
        size = self.told_piece(reader)
        if size != 0:
            self.piece = size
            return size
        trailers = 0
        while not is_end(line_of(reader, "trailer line")):
            trailers += 1
            if trailers > MOST:
                raise HTTPException(f"got more than {MOST} trailers")
        self.finish()
        self.piece = None
        return None

    def pieces(self: inout[Self], reader: Cell[OpenFile], count: int) -> bytes:
        whole = bytearray()
        try:
            while True:
                size = self.next_piece(reader)
                if size is None:
                    return whole.seen()
                wanted = count - len(whole)
                if count >= 0 and wanted <= size:
                    last = whole_of(reader, wanted)
                    self.piece = size - wanted
                    if len(whole) == 0:
                        return last
                    whole.add_bytes(last)
                    return whole.seen()
                whole.add_bytes(whole_of(reader, size))
                self.piece = 0
        except IncompleteRead as error:
            raise IncompleteRead(whole.seen()) from error

    def counted(self: inout[Self], part: bytes, is_asked: bool) -> bytes:
        if len(part) == 0 and is_asked:
            self.finish()
        elif self.left >= 0:
            self.left -= len(part)
            if self.left == 0:
                self.finish()
        return part

    def clipped(self, count: int) -> int:
        return self.left if self.left >= 0 and (count < 0 or count > self.left) else count

    def chunk(self: inout[Self], count: int) -> bytes:
        reader = self.source()
        if reader is None or self.is_head:
            return b""
        if not self.is_chunked:
            wanted = self.clipped(count)
            return self.counted(reader.at().chunk(wanted) if wanted > 0 else b"", wanted > 0)
        size = self.next_piece(reader)
        if size is None or count == 0:
            return b""
        part = reader.at().chunk(min(count, size))
        if len(part) == 0:
            raise IncompleteRead(b"")
        self.piece = size - len(part)
        return part

    def all(self: inout[Self]) -> bytes:
        reader = self.source()
        if reader is None:
            return b""
        if self.is_head:
            self.finish()
            return b""
        if self.is_chunked:
            return self.pieces(reader, -1)
        try:
            return reader.at().all() if self.left < 0 else whole_of(reader, self.left)
        finally:
            self.left = min(self.left, 0)
            self.finish()

    def read(self: inout[Self], count: int) -> bytes:
        reader = self.source()
        if reader is None:
            return b""
        if self.is_head:
            self.finish()
            return b""
        if self.is_chunked:
            return self.pieces(reader, count)
        wanted = self.clipped(count)
        return self.counted(reader.at().read(wanted), wanted > 0)

    def readline(self: inout[Self], limit: int) -> bytes:
        reader = self.source()
        if reader is None or self.is_head:
            return b""
        if not self.is_chunked:
            wanted = self.clipped(limit)
            return self.counted(reader.at().readline(wanted), wanted != 0)
        whole = bytearray()
        while limit < 0 or len(whole) < limit:
            count = self.line_ahead(reader)
            if self.source() is None:
                break
            part = self.pieces(reader, count if limit < 0 else min(count, limit - len(whole)))
            whole.add_bytes(part)
            if len(part) == 0 or part.endswith(b"\n"):
                break
        return whole.seen()

    def line_ahead(self: inout[Self], reader: Cell[OpenFile]) -> int:
        try:
            size = self.next_piece(reader)
        except IncompleteRead:
            return 1
        if size is None or size < 0 or not reader.at().fill():
            return 1
        stop = min(len(reader.at().ahead), reader.at().at + size)
        found = bytes_first(reader.at().ahead.held, "\n", reader.at().at, stop)
        return (stop if found < 0 else found + 1) - reader.at().at

    def fill(self: inout[Self]) -> bool:
        return False

    def move(self: inout[Self], by: int, whence: int) -> int:
        return -29

    def end(self: inout[Self]) -> int:
        self.finish()
        return 0

    def leave(self: inout[Self]) -> None:
        pass

    def number(self) -> int:
        reader = self.reader
        return -1 if reader is None else reader.at().number()

    def must_be_open(self, text: str) -> None:
        if not text.startswith("read"):
            super().must_be_open(text)


class HTTPResponse(BinaryIO):
    status: int
    reason: str
    version: int
    headers: HTTPMessage

    def __init__(
        self, raw: own[OpenFile], first: tuple[int, int, str], headers: own[HTTPMessage], url: str
    ) -> None:
        super().__init__(raw, "rb")
        self.version = first[0]
        self.status = first[1]
        self.reason = first[2]
        self.headers = headers
        self.__url: str = url

    @property
    def length(self) -> int | None:
        raw = self.stream().at()
        if isinstance(raw, Body) and raw.left >= 0 and not raw.is_chunked:
            return raw.left
        return None

    @property
    def code(self) -> int:
        return self.status

    @property
    def url(self) -> str:
        if not self.__url:
            raise AttributeError("'HTTPResponse' object has no attribute 'url'")
        return self.__url

    @inner
    def came_from(self: inout[Self], url: str) -> None:
        self.__url = url

    def read(self: inout[Self], amt: int | None = None) -> bytes:
        return super().read(None if amt is None or amt < 0 else amt)

    def geturl(self) -> str:
        return self.url

    def getcode(self) -> int:
        return self.status

    def info(self) -> borrow[HTTPMessage]:
        return self.headers

    def isclosed(self) -> bool:
        raw = self.stream().at()
        return raw.source() is None if isinstance(raw, Body) else raw.is_closed

    def getheader(self, name: str) -> str | None:
        found = self.headers.get_all(name)
        return None if found is None else ", ".join(found)

    def getheader__2[D](self, name: str, default: own[D]) -> str | D:
        found = self.headers.get_all(name)
        if found is None:
            return default
        return ", ".join(found)

    def getheaders(self) -> list[tuple[str, str]]:
        return self.headers.items()


def will_end(headers: HTTPMessage, is_old: bool) -> bool:
    kept = headers.told("connection").lower()
    if not is_old:
        return "close" in kept
    if headers.told("keep-alive") or "keep-alive" in kept:
        return False
    return "keep-alive" not in headers.told("proxy-connection").lower()


def length_told(headers: HTTPMessage, status: int, method: str) -> int:
    if status in (204, 304) or status < 200 or method == "HEAD":
        return 0
    given = headers.told("content-length")
    if not given or headers.told("transfer-encoding").lower() == "chunked":
        return -1
    try:
        return max(number_in(given, 10), -1)
    except ValueError:
        return -1


def answer_of(reader: Cell[OpenFile], turn: Turn, method: str, url: str) -> tuple[HTTPResponse, bool]:
    interim = 0
    version, status, reason = status_line(reader)
    while status == 100:
        header_lines(reader)
        interim += 1
        if interim == MOST:
            raise HTTPException(f"got more than {MOST} interim responses")
        version, status, reason = status_line(reader)
    is_old = version in ("HTTP/1.0", "HTTP/0.9")
    if not is_old and not version.startswith("HTTP/1."):
        raise UnknownProtocol(version)
    headers = message_of(header_lines(reader))
    body = Body(reader, turn)
    body.is_head = method == "HEAD"
    body.is_chunked = headers.told("transfer-encoding").lower() == "chunked"
    body.left = length_told(headers, status, method)
    ends = will_end(headers, is_old) or body.left < 0 and not body.is_chunked
    return HTTPResponse(body, (10 if is_old else 11, status, reason), headers, url), ends


def empty_answer(status: int, reason: str, url: str) -> HTTPResponse:
    return HTTPResponse(Body(None, Turn(cell(True))), (11, status, reason), HTTPMessage([]), url)
