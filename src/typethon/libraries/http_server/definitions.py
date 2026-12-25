from __future__ import annotations

import os
import time
from collections.abc import Callable, Iterator
from typing import Any, ClassVar, Final, Self

from typethon import inout, own
from typethon.libraries.http.definitions import HTTPException, HTTPStatus
from typethon.libraries.mimetypes.definitions import guess_type
from typethon.libraries.urllib_parse.definitions import quote, unquote, urlsplit

ERROR_PAGE: Final = ""
LISTING_STYLE: Final = ""
LISTING_CUTS_QUERY: Final = 0
SYSTEM: Final = ""
SERVER: Final = ""
HEADS_BAD_REQUESTS: Final = 0
LONGEST: Final = 65536
MOST_HEADERS: Final = 100
WEEKDAYS: Final[tuple[str, ...]] = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTHS: Final[tuple[str, ...]] = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
LAST_CONTROL: Final = 0x9F
DELETE: Final = 0x7F
DAYS_TO_1970: Final = 719468
PENDING: list[bytes] = []
CLOSING: list[bool] = [True]


class Connection:
    def __init__(self, number: int) -> None:
        self.number: int = number

    def getpeername(self) -> tuple[str, int]:
        return ttw__native_httpd_peer_host(self.number), ttw__native_httpd_peer_port(self.number)

    def settimeout(self, value: float) -> None:
        ttw__native_httpd_patience(self.number, value)


class SocketReader:
    def __init__(self, number: int) -> None:
        self.number: int = number

    def read(self, size: int = -1) -> bytes:
        return ttw__native_httpd_read(self.number, size, False)

    def readline(self, size: int = -1) -> bytes:
        return ttw__native_httpd_read(self.number, size, True)

    def readlines(self) -> list[bytes]:
        return [line for line in self]

    def __iter__(self) -> Iterator[bytes]:
        while True:
            line = self.readline()
            if line == b"":
                return
            yield line


class SocketWriter:
    def __init__(self, number: int) -> None:
        self.number: int = number

    def write(self, b: bytes) -> int:
        ttw__native_httpd_write(self.number, b)
        return len(b)

    def writelines(self, lines: list[bytes]) -> None:
        for line in lines:
            self.write(line)

    def flush(self) -> None:
        return


class HTTPMessage:
    def __init__(self, held: own[list[tuple[str, str]]], bare: bool = False) -> None:
        self.held: list[tuple[str, str]] = held
        self.bare: bool = bare

    def check(self, name: str) -> None:
        if self.bare:
            raise AttributeError(f"'dict' object has no attribute '{name}'")

    def find(self, name: str) -> str | None:
        wanted = name.lower()
        for key, value in self.held:
            if key.lower() == wanted:
                return value
        return None

    def get(self, name: str, failobj: str | None = None) -> str | None:
        found = self.find(name)
        return failobj if found is None else found

    def get__text(self, name: str, failobj: str) -> str:
        found = self.find(name)
        return failobj if found is None else found

    def get__number(self, name: str, failobj: int) -> str | int:
        found = self.find(name)
        if found is None:
            return failobj
        return found

    def get_all(self, name: str) -> list[str] | None:
        self.check("get_all")
        wanted = name.lower()
        found = [value for key, value in self.held if key.lower() == wanted]
        return found if len(found) > 0 else None

    def get_content_type(self) -> str:
        self.check("get_content_type")
        found = self.find("Content-Type")
        kind = "" if found is None else found.partition(";")[0].strip().lower()
        return kind if kind.count("/") == 1 else "text/plain"

    def keys(self) -> list[str]:
        return [key for key, _ in self.held]

    def values(self) -> list[str]:
        return [value for _, value in self.held]

    def items(self) -> list[tuple[str, str]]:
        return [(key, value) for key, value in self.held]

    def __getitem__(self, name: str) -> str | None:
        return self.find(name)

    def __contains__(self, name: str) -> bool:
        return self.find(name) is not None

    def __iter__(self) -> Iterator[str]:
        for key, _ in self.held:
            yield key

    def __len__(self) -> int:
        return len(self.held)

    def __str__(self) -> str:
        if self.bare:
            return "{}"
        return "".join([f"{key}: {value}\n" for key, value in self.held]) + "\n"


class HeadersTooLong(HTTPException):
    def __init__(self, title: str, text: str) -> None:
        super().__init__(text)
        self.title: str = title


def header_lines(rfile: SocketReader) -> list[str]:
    found: list[str] = []
    while True:
        line = rfile.readline(LONGEST + 1)
        if len(line) > LONGEST:
            raise HeadersTooLong("Line too long", f"got more than {LONGEST} bytes when reading header line")
        if len(found) >= MOST_HEADERS:
            raise HeadersTooLong("Too many headers", f"got more than {MOST_HEADERS} headers")
        if line in (b"\r\n", b"\n", b""):
            return found
        found.append(line.decode("latin-1"))


def is_header_name(text: str) -> bool:
    return text != "" and all("!" <= c <= "~" for c in text)


def header_pairs(lines: list[str]) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for line in lines:
        if line[0] in " \t":
            if len(found) == 0:
                continue
            key, value = found[-1]
            found[-1] = (key, value + line)
            continue
        name, colon, rest = line.partition(":")
        if colon == "" or not is_header_name(name):
            break
        found.append((name, rest.lstrip(" \t")))
    return [(name, text.rstrip("\r\n")) for name, text in found]


def broken_time(seconds: int, local: bool) -> list[int]:
    ttw__native_tm_break(seconds, local)
    return [ttw__native_tm_part(i) for i in range(7)]


def clock_text(t: list[int]) -> str:
    return f"{t[3]:02d}:{t[4]:02d}:{t[5]:02d}"


def http_date(timestamp: float) -> str:
    t = broken_time(int(timestamp), False)
    return f"{WEEKDAYS[t[6]]}, {t[2]:02d} {MONTHS[t[1] - 1]} {t[0]:04d} {clock_text(t)} GMT"


def days_since_1970(year: int, month: int, day: int) -> int:
    y = year - (1 if month <= 2 else 0)
    of_year = (153 * ((month + 9) % 12) + 2) // 5 + day - 1
    of_era = y % 400 * 365 + y % 400 // 4 - y % 400 // 100 + of_year
    return y // 400 * 146097 + of_era - DAYS_TO_1970


def date_seconds(text: str) -> int | None:
    parts = text.replace(",", " ").split()
    if len(parts) != 6 or parts[2] not in MONTHS or parts[5] not in ("GMT", "UTC", "+0000", "-0000"):
        return None
    clock = parts[4].split(":")
    if len(clock) != 3 or not all(part.isdecimal() for part in [parts[1], parts[3], *clock]):
        return None
    month = MONTHS.index(parts[2]) + 1
    days = days_since_1970(int(parts[3]), month, int(parts[1]))
    return days * 86400 + int(clock[0]) * 3600 + int(clock[1]) * 60 + int(clock[2])


def escaped(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def without_controls(text: str) -> str:
    if text.isprintable() and "\\" not in text:
        return text
    out: list[str] = []
    for c in text:
        code = ord(c)
        shown = code < 32 or DELETE <= code <= LAST_CONTROL
        out.append(f"\\x{code:02x}" if shown else "\\\\" if c == "\\" else c)
    return "".join(out)


def version_of(text: str) -> tuple[int, int] | None:
    parts = text.removeprefix("HTTP/").split(".")
    if not text.startswith("HTTP/") or len(parts) != 2:
        return None
    if not all(part.isdigit() and len(part) <= 10 for part in parts):
        return None
    return int(parts[0]), int(parts[1])


def status_texts(code: int) -> tuple[str, str] | None:
    for status in HTTPStatus:
        if status.value == code:
            return status.phrase, status.description
    return None


class BaseHTTPRequestHandler:
    server_version: ClassVar[str] = SERVER
    sys_version: ClassVar[str] = SYSTEM
    protocol_version: ClassVar[str] = "HTTP/1.0"
    default_request_version: ClassVar[str] = "HTTP/0.9"
    error_message_format: ClassVar[str] = ERROR_PAGE
    error_content_type: ClassVar[str] = "text/html;charset=utf-8"
    timeout: ClassVar[float] = 0.0

    def __init__(self, request: Connection, client_address: tuple[str, int], server: HTTPServer) -> None:
        self.request: Connection = request
        self.connection: Connection = request
        self.client_address: tuple[str, int] = client_address
        self.server: HTTPServer = server
        self.rfile: SocketReader = SocketReader(request.number)
        self.wfile: SocketWriter = SocketWriter(request.number)
        self.raw_requestline: bytes = b""
        self.requestline: str = ""
        self.request_version: str = ""
        self.command: str = ""
        self.path: str = ""
        self.headers: HTTPMessage = HTTPMessage([])

    @property
    def close_connection(self) -> bool:
        return CLOSING[0]

    @close_connection.setter
    def close_connection(self: inout[Self], value: bool) -> None:
        CLOSING[0] = value

    def setup(self: inout[Self]) -> None:
        PENDING.clear()
        if self.timeout > 0.0:
            self.connection.settimeout(self.timeout)

    def finish(self: inout[Self]) -> None:
        self.wfile.flush()

    def handle(self: inout[Self]) -> None:
        CLOSING[0] = True
        self.handle_one_request()
        while not CLOSING[0]:
            self.handle_one_request()

    def dispatch_to_do(self: inout[Self], command: str) -> bool:
        return command == ""

    def handle_one_request(self: inout[Self]) -> None:
        try:
            self.raw_requestline = self.rfile.readline(LONGEST + 1)
            if len(self.raw_requestline) > LONGEST:
                self.requestline = ""
                self.request_version = ""
                self.command = ""
                self.send_error(HTTPStatus.REQUEST_URI_TOO_LONG)
                return
            if self.raw_requestline == b"":
                CLOSING[0] = True
                return
            if not self.parse_request():
                return
            if not self.dispatch_to_do(self.command):
                self.send_error(HTTPStatus.NOT_IMPLEMENTED, f"Unsupported method ({self.command!r})")
                return
            self.wfile.flush()
        except TimeoutError as e:
            self.log_error("Request timed out: %s", repr(e))
            CLOSING[0] = True

    def refuse_line(self: inout[Self], message: str) -> bool:
        if HEADS_BAD_REQUESTS == 1:
            self.request_version = ""
        self.send_error(HTTPStatus.BAD_REQUEST, message)
        return False

    def parse_version(self: inout[Self], version: str) -> bool:
        number = version_of(version)
        if number is None:
            return self.refuse_line(f"Bad request version ({version!r})")
        if HEADS_BAD_REQUESTS == 1:
            self.request_version = version
        if number >= (1, 1) and self.protocol_version >= "HTTP/1.1":
            CLOSING[0] = False
        if number >= (2, 0):
            base = version.split("/", 1)[1]
            self.send_error(HTTPStatus.HTTP_VERSION_NOT_SUPPORTED, f"Invalid HTTP version ({base})")
            return False
        self.request_version = version
        return True

    def parse_request(self: inout[Self]) -> bool:
        self.command = ""
        self.request_version = self.default_request_version
        CLOSING[0] = True
        self.requestline = self.raw_requestline.decode("latin-1").rstrip("\r\n")
        words = self.requestline.split()
        if len(words) == 0:
            return False
        if len(words) >= 3 and not self.parse_version(words[-1]):
            return False
        if not 2 <= len(words) <= 3:
            return self.refuse_line(f"Bad request syntax ({self.requestline!r})")
        if len(words) == 2 and words[0] != "GET":
            return self.refuse_line(f"Bad HTTP/0.9 request type ({words[0]!r})")
        self.command = words[0]
        self.path = "/" + words[1].lstrip("/") if words[1].startswith("//") else words[1]
        if HEADS_BAD_REQUESTS == 1 and len(words) == 2:
            self.headers = HTTPMessage([], True)
            return True
        return self.read_headers()

    def read_headers(self: inout[Self]) -> bool:
        try:
            self.headers = HTTPMessage(header_pairs(header_lines(self.rfile)))
        except HeadersTooLong as err:
            self.send_error(HTTPStatus.REQUEST_HEADER_FIELDS_TOO_LARGE, err.title, str(err))
            return False
        return self.settle_connection()

    def settle_connection(self: inout[Self]) -> bool:
        kind = self.headers.get__text("Connection", "").lower()
        keeps = self.protocol_version >= "HTTP/1.1"
        if kind == "close":
            CLOSING[0] = True
        elif kind == "keep-alive" and keeps:
            CLOSING[0] = False
        expect = self.headers.get__text("Expect", "").lower()
        if expect == "100-continue" and keeps and self.request_version >= "HTTP/1.1":
            return self.handle_expect_100()
        return True

    def handle_expect_100(self: inout[Self]) -> bool:
        self.send_response_only(HTTPStatus.CONTINUE)
        self.end_headers()
        return True

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        texts = status_texts(code)
        short, long = ("???", "???") if texts is None else texts
        said = short if message is None else message
        reason = long if explain is None else explain
        self.log_error("code %d, message %s", code, said)
        self.send_response(code, said)
        self.send_header("Connection", "close")
        body = b""
        if code >= 200 and code not in (204, 205, 304):
            page = self.error_message_format
            values = {"code": str(code), "message": escaped(said), "explain": escaped(reason)}
            body = filled(page, values).encode("utf-8")
            self.send_header("Content-Type", self.error_content_type)
            self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD" and body != b"":
            self.wfile.write(body)

    def send_response(self, code: int, message: str | None = None) -> None:
        self.log_request(code)
        self.send_response_only(code, message)
        self.send_header("Server", self.version_string())
        self.send_header("Date", self.date_time_string())

    def send_response_only(self, code: int, message: str | None = None) -> None:
        if self.request_version == "HTTP/0.9":
            return
        texts = status_texts(code)
        said = ("" if texts is None else texts[0]) if message is None else message
        PENDING.append(f"{self.protocol_version} {code} {said}\r\n".encode("latin-1"))

    def send_header(self, keyword: str, value: str | int) -> None:
        text = str(value)
        if self.request_version != "HTTP/0.9":
            PENDING.append(f"{keyword}: {text}\r\n".encode("latin-1"))
        if keyword.lower() == "connection":
            if text.lower() == "close":
                CLOSING[0] = True
            elif text.lower() == "keep-alive":
                CLOSING[0] = False

    def end_headers(self) -> None:
        if self.request_version != "HTTP/0.9":
            PENDING.append(b"\r\n")
            self.flush_headers()

    def flush_headers(self) -> None:
        self.wfile.write(b"".join(PENDING))
        PENDING.clear()

    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        self.log_message('"%s" %s %s', self.requestline, str(code), str(size))

    def log_error(self, format: str, *args: Any) -> None:  # noqa: ANN401
        self.log_message(format, *args)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: ANN401
        said = without_controls(format % args)
        ttw__native_fs_warn(f"{self.address_string()} - - [{self.log_date_time_string()}] {said}")

    def version_string(self) -> str:
        return self.server_version + " " + self.sys_version

    def date_time_string(self, timestamp: float | None = None) -> str:
        return http_date(time.time() if timestamp is None else timestamp)

    def log_date_time_string(self) -> str:
        t = broken_time(int(time.time()), True)
        return f"{t[2]:02d}/{MONTHS[t[1] - 1]}/{t[0]:04d} {clock_text(t)}"

    def address_string(self) -> str:
        return self.client_address[0]


def filled(page: str, values: dict[str, str]) -> str:
    return page.replace("%(code)d", "%(code)s") % values


class SimpleHTTPRequestHandler(BaseHTTPRequestHandler):
    server_version: ClassVar[str] = "SimpleHTTP/" + SERVER.removeprefix("BaseHTTP/")
    extensions_map: ClassVar[dict[str, str]] = {
        ".gz": "application/gzip",
        ".Z": "application/octet-stream",
        ".bz2": "application/x-bzip2",
        ".xz": "application/x-xz",
    }

    def __init__(
        self,
        request: Connection,
        client_address: tuple[str, int],
        server: HTTPServer,
        *,
        directory: str | None = None,
    ) -> None:
        super().__init__(request, client_address, server)
        self.directory: str = os.getcwd() if directory is None else directory

    def dispatch_to_do(self: inout[Self], command: str) -> bool:
        if command == "GET":
            self.do_GET()
            return True
        if command == "HEAD":
            self.do_HEAD()
            return True
        return False

    def do_GET(self) -> None:
        body = self.send_head()
        if body is not None:
            self.wfile.write(body)

    def do_HEAD(self) -> None:
        self.send_head()

    def send_head(self) -> bytes | None:
        path = self.translate_path(self.path)
        if os.path.isdir(path):
            parts = urlsplit(self.path)
            if not parts.path.endswith("/"):
                self.send_response(HTTPStatus.MOVED_PERMANENTLY)
                self.send_header("Location", parts._replace(path=parts.path + "/").geturl())
                self.send_header("Content-Length", "0")
                self.end_headers()
                return None
            page = next(
                (p for p in [os.path.join(path, n) for n in ("index.html", "index.htm")] if os.path.isfile(p)), ""
            )
            if page == "":
                return self.list_directory(path)
            path = page
        return self.send_file(path)

    def send_file(self, path: str) -> bytes | None:
        kind = self.guess_type(path)
        if path.endswith("/"):
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return None
        try:
            with open(path, "rb") as f:
                body = f.read()
            changed = os.path.getmtime(path)
        except OSError:
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return None
        since = self.headers.get("If-Modified-Since")
        if since is not None and "If-None-Match" not in self.headers:
            seconds = date_seconds(since)
            if seconds is not None and int(changed) <= seconds:
                self.send_response(HTTPStatus.NOT_MODIFIED)
                self.end_headers()
                return None
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Last-Modified", self.date_time_string(changed))
        self.end_headers()
        return body

    def list_directory(self, path: str) -> bytes | None:
        try:
            names = os.listdir(path)
        except OSError:
            self.send_error(HTTPStatus.NOT_FOUND, "No permission to list directory")
            return None
        names.sort(key=lambda a: a.lower())
        shown = self.path
        if LISTING_CUTS_QUERY == 1:
            shown = shown.split("#", 1)[0].split("?", 1)[0]
        title = f"Directory listing for {escaped(unquote(shown))}"
        out = ["<!DOCTYPE HTML>", '<html lang="en">', "<head>", '<meta charset="utf-8">']
        if LISTING_STYLE != "":
            out.append(LISTING_STYLE)
        out += [f"<title>{title}</title>\n</head>", f"<body>\n<h1>{title}</h1>", "<hr>\n<ul>"]
        for name in names:
            whole = os.path.join(path, name)
            slash = "/" if os.path.isdir(whole) else ""
            mark = "@" if os.path.islink(whole) else slash
            out.append(f'<li><a href="{quote(name + slash)}">{escaped(name + mark)}</a></li>')
        out.append("</ul>\n<hr>\n</body>\n</html>\n")
        body = "\n".join(out).encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        return body

    def translate_path(self, path: str) -> str:
        asked = path.split("?", 1)[0].split("#", 1)[0]
        kept: list[str] = []
        for word in unquote(asked).split("/"):
            if word == ".." and len(kept) > 0:
                kept.pop()
            elif word not in ("", ".", ".."):
                kept.append(word)
        found = "/".join([self.directory.removesuffix("/"), *kept])
        return found + "/" if asked.rstrip().endswith("/") else found

    def guess_type(self, path: str) -> str:
        ext = os.path.splitext(path)[1]
        for known in (ext, ext.lower()):
            if known in self.extensions_map:
                return self.extensions_map[known]
        guess = guess_type(path)[0]
        return "application/octet-stream" if guess is None or guess == "" else guess


class HTTPServer:
    def __init__(
        self,
        server_address: tuple[str, int],
        RequestHandlerClass: own[Callable[[Connection, tuple[str, int], HTTPServer], BaseHTTPRequestHandler]],
    ) -> None:
        self.RequestHandlerClass: Callable[[Connection, tuple[str, int], HTTPServer], BaseHTTPRequestHandler] = (
            RequestHandlerClass
        )
        self.number: int = ttw__native_httpd_listen(server_address[0], server_address[1], 5)
        self.server_address: tuple[str, int] = (
            ttw__native_httpd_host(self.number),
            ttw__native_httpd_port(self.number),
        )
        self.server_port: int = self.server_address[1]

    def fileno(self) -> int:
        return self.number

    def handle_request(self) -> None:
        number = ttw__native_httpd_accept(self.number)
        call = Connection(number)
        try:
            handler = self.RequestHandlerClass(call, call.getpeername(), self)
            handler.setup()
            try:
                handler.handle()
            finally:
                handler.finish()
        except Exception as e:
            line = "-" * 40
            peer = call.getpeername()
            ttw__native_fs_warn(f"{line}\nException occurred during processing of request from {peer}")
            ttw__native_fs_warn(f"{type(e).__name__}: {e}\n{line}")
        finally:
            ttw__native_httpd_hang_up(number)

    def serve_forever(self, poll_interval: float = 0.5) -> None:
        while poll_interval >= 0:
            self.handle_request()

    def server_close(self) -> None:
        ttw__native_httpd_close(self.number)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.server_close()


__all__ = ["BaseHTTPRequestHandler", "HTTPServer", "SimpleHTTPRequestHandler"]
