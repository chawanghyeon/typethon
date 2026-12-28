from __future__ import annotations

import sys
from collections.abc import Callable, Iterator
from enum import IntEnum
from typing import Final, Self

from typethon import inout, own
from typethon.libraries.http.options.definitions import header_charset

TEXTS: Final = ""


class HTTPStatus(IntEnum):
    CONTINUE = 100
    SWITCHING_PROTOCOLS = 101
    PROCESSING = 102
    EARLY_HINTS = 103
    OK = 200
    CREATED = 201
    ACCEPTED = 202
    NON_AUTHORITATIVE_INFORMATION = 203
    NO_CONTENT = 204
    RESET_CONTENT = 205
    PARTIAL_CONTENT = 206
    MULTI_STATUS = 207
    ALREADY_REPORTED = 208
    IM_USED = 226
    MULTIPLE_CHOICES = 300
    MOVED_PERMANENTLY = 301
    FOUND = 302
    SEE_OTHER = 303
    NOT_MODIFIED = 304
    USE_PROXY = 305
    TEMPORARY_REDIRECT = 307
    PERMANENT_REDIRECT = 308
    BAD_REQUEST = 400
    UNAUTHORIZED = 401
    PAYMENT_REQUIRED = 402
    FORBIDDEN = 403
    NOT_FOUND = 404
    METHOD_NOT_ALLOWED = 405
    NOT_ACCEPTABLE = 406
    PROXY_AUTHENTICATION_REQUIRED = 407
    REQUEST_TIMEOUT = 408
    CONFLICT = 409
    GONE = 410
    LENGTH_REQUIRED = 411
    PRECONDITION_FAILED = 412
    REQUEST_ENTITY_TOO_LARGE = 413
    REQUEST_URI_TOO_LONG = 414
    UNSUPPORTED_MEDIA_TYPE = 415
    REQUESTED_RANGE_NOT_SATISFIABLE = 416
    EXPECTATION_FAILED = 417
    IM_A_TEAPOT = 418
    MISDIRECTED_REQUEST = 421
    UNPROCESSABLE_ENTITY = 422
    LOCKED = 423
    FAILED_DEPENDENCY = 424
    TOO_EARLY = 425
    UPGRADE_REQUIRED = 426
    PRECONDITION_REQUIRED = 428
    TOO_MANY_REQUESTS = 429
    REQUEST_HEADER_FIELDS_TOO_LARGE = 431
    UNAVAILABLE_FOR_LEGAL_REASONS = 451
    INTERNAL_SERVER_ERROR = 500
    NOT_IMPLEMENTED = 501
    BAD_GATEWAY = 502
    SERVICE_UNAVAILABLE = 503
    GATEWAY_TIMEOUT = 504
    HTTP_VERSION_NOT_SUPPORTED = 505
    VARIANT_ALSO_NEGOTIATES = 506
    INSUFFICIENT_STORAGE = 507
    LOOP_DETECTED = 508
    NOT_EXTENDED = 510
    NETWORK_AUTHENTICATION_REQUIRED = 511

    @property
    def phrase(self) -> str:
        return status_text(self.value, 1)

    @property
    def description(self) -> str:
        return status_text(self.value, 2)

    @property
    def is_informational(self) -> bool:
        return 100 <= self.value <= 199

    @property
    def is_success(self) -> bool:
        return 200 <= self.value <= 299

    @property
    def is_redirection(self) -> bool:
        return 300 <= self.value <= 399

    @property
    def is_client_error(self) -> bool:
        return 400 <= self.value <= 499

    @property
    def is_server_error(self) -> bool:
        return 500 <= self.value <= 599


def status_text(status: int, part: int) -> str:
    for line in TEXTS.split("\n"):
        parts = line.split("\t")
        if parts[0] == str(status):
            return parts[part]
    return ""


def phrases() -> dict[int, str]:
    found: dict[int, str] = {}
    for line in TEXTS.split("\n"):
        parts = line.split("\t")
        found[int(parts[0])] = parts[1]
    return found


responses: dict[int, str] = phrases()


class HTTPMessage:
    def __init__(self, *, ttw__held: own[list[tuple[str, str]] | None] = None, ttw__bare: bool = False) -> None:
        self.ttw__held: list[tuple[str, str]] = [] if ttw__held is None else ttw__held
        self.ttw__bare: bool = ttw__bare

    def ttw__check(self, name: str) -> None:
        if self.ttw__bare:
            raise AttributeError(f"'dict' object has no attribute '{name}'")

    def ttw__find(self, name: str) -> str | None:
        wanted = name.lower()
        for key, value in self.ttw__held:
            if key.lower() == wanted:
                return value
        return None

    def ttw__listed(self, name: str) -> str:
        found = self.ttw__find(name)
        return "" if found is None else found

    def get(self, name: str, failobj: str | None = None) -> str | None:
        found = self.ttw__find(name)
        return failobj if found is None else found

    def ttw__get__text(self, name: str, failobj: str) -> str:
        found = self.ttw__find(name)
        return failobj if found is None else found

    def ttw__get__number(self, name: str, failobj: int) -> str | int:
        found = self.ttw__find(name)
        if found is None:
            return failobj
        return found

    def get_all(self, name: str) -> list[str] | None:
        self.ttw__check("get_all")
        wanted = name.lower()
        found = [value for key, value in self.ttw__held if key.lower() == wanted]
        return found if len(found) > 0 else None

    def ttw__get_all__list(self, name: str, failobj: list[str]) -> list[str]:
        found = self.get_all(name)
        return list(failobj) if found is None else found

    def get_content_type(self) -> str:
        self.ttw__check("get_content_type")
        found = self.ttw__find("Content-Type")
        kind = "" if found is None else found.partition(";")[0].strip().lower()
        return kind if kind.count("/") == 1 else "text/plain"

    def get_content_charset(self, failobj: str | None = None) -> str | None:
        found = self.ttw__charset()
        return failobj if found is None else found

    def ttw__get_content_charset__text(self, failobj: str) -> str:
        found = self.ttw__charset()
        return failobj if found is None else found

    def ttw__charset(self) -> str | None:
        self.ttw__check("get_content_charset")
        found = self.ttw__find("Content-Type")
        return None if found is None else header_charset(found)

    def keys(self) -> list[str]:
        return [key for key, _ in self.ttw__held]

    def values(self) -> list[str]:
        return [value for _, value in self.ttw__held]

    def items(self) -> list[tuple[str, str]]:
        return [(key, value) for key, value in self.ttw__held]

    def __getitem__(self, name: str) -> str | None:
        return self.ttw__find(name)

    def __contains__(self, name: str) -> bool:
        return self.ttw__find(name) is not None

    def __iter__(self) -> Iterator[str]:
        for key, _ in self.ttw__held:
            yield key

    def __len__(self) -> int:
        return len(self.ttw__held)

    def __str__(self) -> str:
        if self.ttw__bare:
            return "{}"
        return "".join([f"{key}: {value}\n" for key, value in self.ttw__held]) + "\n"


def is_header_name(text: str) -> bool:
    return text != "" and all("!" <= c <= "~" for c in text)


def header_pairs(lines: list[str]) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    kept = False
    for line in lines:
        if line[0] in " \t":
            if kept:
                key, value = found[-1]
                found[-1] = (key, value + line)
            continue
        kept = line[0] != ":" and not line.startswith("From ")
        if not kept:
            continue
        name, colon, rest = line.partition(":")
        if colon == "" or not is_header_name(name):
            break
        found.append((name, rest.lstrip(" \t")))
    return [(name, text.rstrip("\r\n")) for name, text in found]


def read_size(size: int | None) -> int:
    if size is not None and size < -1:
        raise ValueError("read length must be non-negative or -1")
    return -1 if size is None else size


if sys.version_info >= (3, 12):

    def asked_size(amt: int | None) -> tuple[str, int]:
        return ("all", -1) if amt is None or amt < 0 else ("read", amt)

else:

    def asked_size(amt: int | None) -> tuple[str, int]:
        return ("all", -1) if amt is None else ("read", amt)


class AnswerBody:
    def __init__(self, content: own[bytes]) -> None:
        self.content: bytes = content
        self.place: int = 0
        self.shut: bool = False

    def left(self) -> int:
        return len(self.content) - self.place

    def line_size(self, limit: int) -> int:
        end = self.content.find(b"\n", self.place)
        size = self.left() if end < 0 else end + 1 - self.place
        return size if limit < 0 else min(size, limit)

    def step(self: inout[Self], act: str, size: int) -> bytes:
        if act == "close":
            self.shut = True
        if act == "look" or self.shut:
            return b""
        if act == "line":
            most = self.line_size(size)
        else:
            most = read_size(size) if self.left() > 0 else 0
        count = self.left() if most < 0 else min(most, self.left())
        if self.place == 0 and count == len(self.content):
            whole, self.content = self.content, b""
            return whole
        start = self.place
        self.place += count
        return self.content[start : self.place]


def answer_steps(content: own[bytes]) -> Callable[[str, int], tuple[bytes, int, bool]]:
    body = AnswerBody(content)

    def step(act: str, size: int) -> tuple[bytes, int, bool]:
        taken = body.step(act, size)
        return taken, body.left(), body.shut

    return step


class HTTPResponse:
    def __init__(
        self,
        *,
        ttw__status: int,
        ttw__reason: str,
        ttw__headers: HTTPMessage,
        ttw__content: own[bytes],
        ttw__url: str,
        ttw__sized: bool,
    ) -> None:
        self.status: int = ttw__status
        self.reason: str = ttw__reason
        self.headers: HTTPMessage = ttw__headers
        self.ttw__address: str = ttw__url
        self.ttw__sized: bool = ttw__sized
        self.ttw__steps: Callable[[str, int], tuple[bytes, int, bool]] = answer_steps(ttw__content)

    def read(self, amt: int | None = None) -> bytes:
        act, size = asked_size(amt)
        taken, _, _ = self.ttw__steps(act, size)
        return taken

    def readline(self, limit: int = -1) -> bytes:
        taken, _, _ = self.ttw__steps("line", limit)
        return taken

    def readlines(self) -> list[bytes]:
        return [line for line in self]

    def __iter__(self) -> Iterator[bytes]:
        line = self.readline()
        while line != b"":
            yield line
            line = self.readline()

    @property
    def length(self) -> int | None:
        _, left, _ = self.ttw__steps("look", 0)
        return left if self.ttw__sized else None

    @property
    def closed(self) -> bool:
        _, _, shut = self.ttw__steps("look", 0)
        return shut

    @property
    def code(self) -> int:
        return self.status

    @property
    def msg(self) -> str:
        if self.ttw__address == "":
            raise AttributeError("`msg` holds the headers of this answer; write `headers`")
        return self.reason

    @property
    def url(self) -> str:
        if self.ttw__address == "":
            raise AttributeError("'HTTPResponse' object has no attribute 'url'")
        return self.ttw__address

    def readable(self) -> bool:
        return True

    def getheader(self, name: str, default: str | None = None) -> str | None:
        found = self.headers.get_all(name)
        return default if found is None else ", ".join(found)

    def ttw__getheader__text(self, name: str, default: str) -> str:
        found = self.getheader(name)
        return default if found is None else found

    def getheaders(self) -> list[tuple[str, str]]:
        return self.headers.items()

    def getcode(self) -> int:
        return self.status

    def geturl(self) -> str:
        return self.url

    def info(self) -> HTTPMessage:
        return self.headers

    def close(self) -> None:
        self.ttw__steps("close", 0)

    def __enter__(self) -> Self:
        if self.closed:
            raise ValueError("I/O operation on closed file.")
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()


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


class ResponseNotReady(ImproperConnectionState):
    pass


class BadStatusLine(HTTPException):
    pass


class RemoteDisconnected(ConnectionResetError):
    pass


__all__ = [
    "BadStatusLine",
    "CannotSendRequest",
    "HTTPException",
    "HTTPMessage",
    "HTTPResponse",
    "HTTPStatus",
    "ImproperConnectionState",
    "InvalidURL",
    "NotConnected",
    "RemoteDisconnected",
    "ResponseNotReady",
    "UnknownProtocol",
    "responses",
]
