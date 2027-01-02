import os
import platform
import sys
import time
import traceback
from collections.abc import Callable
from typing import Any, ClassVar, Self

from _clock import broken
from _http import HTTPException, HTTPMessage, LineTooLong, header_lines, message_of
from _maildates import MONTH_NAMES, formatdate, moment_of, read_date
from http import HTTPStatus
from io import BytesIO
from mimetypes import guess_type
from socket import SO_REUSEADDR, SOL_SOCKET, getfqdn, socket
from typethon import borrow, inout, own
from urllib.parse import quote, unquote, urlsplit, urlunsplit

__all__ = ["BaseHTTPRequestHandler", "HTTPServer", "HTTPStatus", "SimpleHTTPRequestHandler"]
__lacks__ = {
    "CGIHTTPRequestHandler": "Python 3.15 takes it out; write a handler that runs the command with `subprocess.run`",
    "HTTPSServer": "typethon has no TLS server; put the server behind a proxy",
    "ThreadingHTTPServer": "typethon runs one thread; write `HTTPServer`, which answers one request at a time",
    "ThreadingHTTPSServer": "typethon has no TLS server; put the server behind a proxy",
}

LONGEST = 65536
ERROR_PAGE = """\
<!DOCTYPE HTML>
<html lang="en">
    <head>
        <meta charset="utf-8">
        <style type="text/css">
            :root {
                color-scheme: light dark;
            }
        </style>
        <title>Error response</title>
    </head>
    <body>
        <h1>Error response</h1>
        <p>Error code: %(code)d</p>
        <p>Message: %(message)s.</p>
        <p>Error code explanation: %(code)s - %(explain)s.</p>
    </body>
</html>
"""
LISTING_STYLE = '<style type="text/css">\n:root {\ncolor-scheme: light dark;\n}\n</style>'


def escaped(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def without_controls(text: str) -> str:
    out: list[str] = []
    for letter in text:
        code = ord(letter)
        out.append(f"\\x{code:02x}" if code < 32 or 127 <= code < 160 else "\\\\" if letter == "\\" else letter)
    return "".join(out)


def version_of(text: str) -> tuple[int, int] | None:
    parts = text.removeprefix("HTTP/").split(".")
    if not text.startswith("HTTP/") or len(parts) != 2:
        return None
    if not all(part.isdecimal() and len(part) <= 10 for part in parts):
        return None
    return int(parts[0]), int(parts[1])


def status_texts(code: int) -> tuple[str, str]:
    try:
        known = HTTPStatus(code)
    except ValueError:
        return "???", "???"
    return known.phrase, known.description


class BaseHTTPRequestHandler:
    server_version: ClassVar[str] = "BaseHTTP/0.6"
    sys_version: ClassVar[str] = f"Python/{platform.python_version()}"
    protocol_version: ClassVar[str] = "HTTP/1.0"
    default_request_version: ClassVar[str] = "HTTP/0.9"
    error_message_format: ClassVar[str] = ERROR_PAGE
    error_content_type: ClassVar[str] = "text/html;charset=utf-8"
    timeout: ClassVar[float | None] = None
    request: socket
    client_address: tuple[str, int]
    server: HTTPServer
    rfile: BinaryIO
    wfile: BinaryIO
    headers: HTTPMessage
    close_connection: bool
    raw_requestline: bytes
    requestline: str
    request_version: str
    command: str
    path: str

    def __init__(self, request: own[socket], client_address: tuple[str, int], server: HTTPServer) -> None:
        self.rfile = request.makefile("rb", -1)
        self.wfile = request.makefile("wb", 0)
        self.request = request
        self.client_address = client_address
        self.server = server
        self.headers = message_of([])
        self.close_connection = True
        self.raw_requestline = b""
        self.requestline = ""
        self.request_version = ""
        self.command = ""
        self.path = ""
        self.__waiting: list[bytes] = []

    @property
    def connection(self) -> borrow[socket]:
        return self.request

    def setup(self: inout[Self]) -> None:
        if self.timeout is not None:
            self.request.settimeout(self.timeout)

    def finish(self: inout[Self]) -> None:
        if not self.wfile.closed:
            self.wfile.flush()

    def handle(self: inout[Self]) -> None:
        self.close_connection = True
        self.handle_one_request()
        while not self.close_connection:
            self.handle_one_request()

    def handle_one_request(self: inout[Self]) -> None:
        try:
            self.raw_requestline = self.rfile.readline(LONGEST + 1)
            if len(self.raw_requestline) > LONGEST:
                self.requestline = ""
                self.request_version = ""
                self.command = ""
                self.send_error(HTTPStatus.REQUEST_URI_TOO_LONG)
                return
            if len(self.raw_requestline) == 0:
                self.close_connection = True
                return
            if not self.parse_request():
                return
            asked = self.command
            if not raw_call_named(self, "do_", asked):
                self.send_error(HTTPStatus.NOT_IMPLEMENTED, f"Unsupported method ({asked!r})")
                return
            self.wfile.flush()
        except TimeoutError as error:
            self.log_error("Request timed out: %s", repr(error))
            self.close_connection = True

    @inner
    def refused(self: inout[Self], message: str) -> bool:
        self.request_version = ""
        self.send_error(HTTPStatus.BAD_REQUEST, message)
        return False

    @inner
    def has_version(self: inout[Self], version: str) -> bool:
        number = version_of(version)
        if number is None:
            return self.refused(f"Bad request version ({version!r})")
        self.request_version = version
        if number >= (1, 1) and self.protocol_version >= "HTTP/1.1":
            self.close_connection = False
        if number >= (2, 0):
            self.send_error(HTTPStatus.HTTP_VERSION_NOT_SUPPORTED, f"Invalid HTTP version ({version[5:]})")
            return False
        return True

    def parse_request(self: inout[Self]) -> bool:
        self.command = ""
        self.request_version = self.default_request_version
        self.close_connection = True
        line = self.raw_requestline.decode("latin-1").rstrip("\r\n")
        self.requestline = line
        words = line.split()
        if len(words) == 0:
            return False
        if len(words) >= 3 and not self.has_version(words[-1]):
            return False
        if not 2 <= len(words) <= 3:
            return self.refused(f"Bad request syntax ({line!r})")
        if len(words) == 2:
            self.close_connection = True
            if words[0] != "GET":
                return self.refused(f"Bad HTTP/0.9 request type ({words[0]!r})")
        self.command = words[0]
        self.path = "/" + words[1].lstrip("/") if words[1].startswith("//") else words[1]
        if len(words) == 2:
            self.headers = message_of([])
            return True
        return self.has_headers()

    @inner
    def has_headers(self: inout[Self]) -> bool:
        try:
            self.headers = message_of(header_lines(self.rfile.stream()))
        except LineTooLong as error:
            self.send_error(HTTPStatus.REQUEST_HEADER_FIELDS_TOO_LARGE, "Line too long", str(error))
            return False
        except HTTPException as error:
            self.send_error(HTTPStatus.REQUEST_HEADER_FIELDS_TOO_LARGE, "Too many headers", str(error))
            return False
        keeps = self.protocol_version >= "HTTP/1.1"
        kind = self.headers.told("Connection").lower()
        if kind == "close":
            self.close_connection = True
        elif kind == "keep-alive" and keeps:
            self.close_connection = False
        waits = self.headers.told("Expect").lower() == "100-continue"
        if waits and keeps and self.request_version >= "HTTP/1.1":
            return self.handle_expect_100()
        return True

    def handle_expect_100(self: inout[Self]) -> bool:
        self.send_response_only(HTTPStatus.CONTINUE)
        self.end_headers()
        return True

    def send_error(self: inout[Self], code: int, message: str | None = None, explain: str | None = None) -> None:
        short, long = status_texts(code)
        said = short if message is None else message
        reason = long if explain is None else explain
        self.log_error("code %d, message %s", int(code), said)
        self.send_response(code, said)
        self.send_header("Connection", "close")
        body = b""
        if code >= 200 and code not in (204, 205, 304):
            page = self.error_message_format % {"code": code, "message": escaped(said), "explain": escaped(reason)}
            body = page.encode("utf-8", "replace")
            self.send_header("Content-Type", self.error_content_type)
            self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD" and len(body) > 0:
            self.wfile.write(body)

    def send_response(self: inout[Self], code: int, message: str | None = None) -> None:
        self.log_request(code)
        self.send_response_only(code, message)
        self.send_header("Server", self.version_string())
        self.send_header("Date", self.date_time_string())

    def send_response_only(self: inout[Self], code: int, message: str | None = None) -> None:
        if self.request_version == "HTTP/0.9":
            return
        known = status_texts(code)[0]
        said = ("" if known == "???" else known) if message is None else message
        self.__waiting.append(f"{self.protocol_version} {int(code)} {said}\r\n".encode("latin-1"))

    def send_header(self: inout[Self], keyword: str, value: str | int) -> None:
        text = str(value)
        if self.request_version != "HTTP/0.9":
            self.__waiting.append(f"{keyword}: {text}\r\n".encode("latin-1"))
        if keyword.lower() == "connection":
            if text.lower() == "close":
                self.close_connection = True
            elif text.lower() == "keep-alive":
                self.close_connection = False

    def end_headers(self: inout[Self]) -> None:
        if self.request_version != "HTTP/0.9":
            self.__waiting.append(b"\r\n")
            self.flush_headers()

    def flush_headers(self: inout[Self]) -> None:
        whole = b"".join(self.__waiting)
        self.__waiting = []
        if len(whole) > 0:
            self.wfile.write(whole)

    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        shown = str(int(code)) if isinstance(code, int) else code
        self.log_message('"%s" %s %s', self.requestline, shown, str(size))

    def log_error(self, format: str, *args: Any) -> None:
        self.log_message(format, *args)

    def log_message(self, format: str, *args: Any) -> None:
        said = without_controls(format % args)
        sys.stderr.write(f"{self.address_string()} - - [{self.log_date_time_string()}] {said}\n")

    def version_string(self) -> str:
        return f"{self.server_version} {self.sys_version}"

    def date_time_string(self, timestamp: int | float | None = None) -> str:
        return formatdate(timestamp, usegmt=True)

    def log_date_time_string(self) -> str:
        t = broken(int(time.time()), True).fields
        return f"{t[2]:02d}/{MONTH_NAMES[t[1] - 1]}/{t[0]:04d} {t[3]:02d}:{t[4]:02d}:{t[5]:02d}"

    def address_string(self) -> str:
        return self.client_address[0]


class SimpleHTTPRequestHandler(BaseHTTPRequestHandler):
    server_version: ClassVar[str] = "SimpleHTTP/0.6"
    index_pages: ClassVar[tuple[str, ...]] = ("index.html", "index.htm")
    extensions_map: ClassVar[dict[str, str]] = {
        ".gz": "application/gzip",
        ".Z": "application/octet-stream",
        ".bz2": "application/x-bzip2",
        ".xz": "application/x-xz",
    }
    directory: str

    def __init__(
        self,
        request: own[socket],
        client_address: tuple[str, int],
        server: HTTPServer,
        *,
        directory: AnyPath | None = None,
    ) -> None:
        super().__init__(request, client_address, server)
        self.directory = os.getcwd() if directory is None else fspath(directory)

    def do_GET(self: inout[Self]) -> None:
        source = self.send_head()
        if source is not None:
            with source:
                while len(part := source.read(1 << 16)) > 0:
                    self.wfile.write(part)

    def do_HEAD(self: inout[Self]) -> None:
        self.send_head()

    def send_head(self: inout[Self]) -> BinaryIO | None:
        path = self.translate_path(self.path)
        if os.path.isdir(path):
            parts = urlsplit(self.path)
            if not parts.path.endswith(("/", "%2f", "%2F")):
                self.send_response(HTTPStatus.MOVED_PERMANENTLY)
                place = urlunsplit((parts.scheme, parts.netloc, parts.path + "/", parts.query, parts.fragment))
                self.send_header("Location", place)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return None
            pages = [os.path.join(path, name) for name in self.index_pages]
            page = next((page for page in pages if os.path.isfile(page)), "")
            if not page:
                return self.list_directory(path)
            path = page
        return self.file_sent(path)

    @inner
    def file_sent(self: inout[Self], path: str) -> BinaryIO | None:
        kind = self.guess_type(path)
        if path.endswith("/"):
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return None
        try:
            source = open(path, "rb")
        except OSError:
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return None
        about = os.fstat(source.fileno())
        since = self.headers.first("If-Modified-Since")
        if since is not None and "If-None-Match" not in self.headers:
            told = read_date(since)
            if told is not None and (told.zone is None or told.zone == 0):
                moment = moment_of(told)
                if moment is not None and int(about.st_mtime) <= moment:
                    self.send_response(HTTPStatus.NOT_MODIFIED)
                    self.end_headers()
                    return None
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-type", kind)
        self.send_header("Content-Length", str(about.st_size))
        self.send_header("Last-Modified", self.date_time_string(about.st_mtime))
        self.end_headers()
        return source

    def list_directory(self: inout[Self], path: str) -> BinaryIO | None:
        try:
            names = os.listdir(path)
        except OSError:
            self.send_error(HTTPStatus.NOT_FOUND, "No permission to list directory")
            return None
        names.sort(key=lambda name: name.lower())
        shown = escaped(unquote(self.path.partition("#")[0].partition("?")[0]))
        title = f"Directory listing for {shown}"
        out = ["<!DOCTYPE HTML>", '<html lang="en">', "<head>", '<meta charset="utf-8">', LISTING_STYLE]
        out += [f"<title>{title}</title>\n</head>", f"<body>\n<h1>{title}</h1>", "<hr>\n<ul>"]
        for name in names:
            whole = os.path.join(path, name)
            slash = "/" if os.path.isdir(whole) else ""
            mark = "@" if os.path.islink(whole) else slash
            out.append(f'<li><a href="{quote(name + slash)}">{escaped(name + mark)}</a></li>')
        out.append("</ul>\n<hr>\n</body>\n</html>\n")
        body = "\n".join(out).encode("utf-8", "surrogateescape")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        return BytesIO(body)

    def translate_path(self, path: str) -> str:
        asked = unquote(path.partition("#")[0].partition("?")[0])
        kept: list[str] = []
        for word in asked.split("/"):
            if word == ".." and len(kept) > 0:
                kept.pop()
            elif word not in ("", ".", ".."):
                kept.append(word)
        found = self.directory
        for word in kept:
            found = os.path.join(found, word)
        return found + "/" if asked.endswith("/") else found

    def guess_type(self, path: AnyPath) -> str:
        text = fspath(path)
        ending = os.path.splitext(text)[1]
        for known in (ending, ending.lower()):
            if known in self.extensions_map:
                return self.extensions_map[known]
        return guess_type(text)[0] or "application/octet-stream"


class Served:
    def __init__(
        self,
        sock: own[socket],
        address: tuple[str, int],
        makes: own[Callable[[own[socket], tuple[str, int], HTTPServer], BaseHTTPRequestHandler]],
    ) -> None:
        self.sock: socket = sock
        self.address: tuple[str, int] = address
        self.name: str = getfqdn(address[0])
        self.makes: Callable[[own[socket], tuple[str, int], HTTPServer], BaseHTTPRequestHandler] = makes


def listening(address: tuple[str, int]) -> socket:
    made = socket()
    made.setsockopt(SOL_SOCKET, SO_REUSEADDR, 1)
    made.bind(address)
    made.listen(5)
    return made


@handle
class HTTPServer:
    def __init__(self, served: Cell[Served]) -> None:
        self.__served: Cell[Served] = served

    @property
    def server_address(self) -> tuple[str, int]:
        return self.__served.at().address

    @property
    def server_port(self) -> int:
        return self.__served.at().address[1]

    @property
    def server_name(self) -> str:
        return self.__served.at().name

    def fileno(self) -> int:
        return self.__served.at().sock.fileno()

    def handle_request(self) -> None:
        if self.fileno() < 0:
            raise ValueError("Invalid file descriptor: -1")
        try:
            request, place = self.__served.at().sock.accept()
        except OSError:
            return
        try:
            handler = self.__served.at().makes(request, place, self)
            handler.setup()
            try:
                handler.handle()
            finally:
                handler.finish()
        except Exception as error:
            line = "-" * 40
            sys.stderr.write(f"{line}\nException occurred during processing of request from {place}\n")
            traceback.print_exception(error)
            sys.stderr.write(f"{line}\n")

    def serve_forever(self, poll_interval: float = 0.5) -> None:
        while True:
            self.handle_request()

    def server_close(self) -> None:
        self.__served.at().sock.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.server_close()


def HTTPServer__made(
    server_address: tuple[str, int],
    RequestHandlerClass: own[Callable[[own[socket], tuple[str, int], HTTPServer], BaseHTTPRequestHandler]],
) -> HTTPServer:
    made = listening(server_address)
    address = made.getsockname()
    return HTTPServer(cell(Served(made, address, RequestHandlerClass)))
