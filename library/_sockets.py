import sys
from typing import Self

from errno import EAGAIN, EINPROGRESS, EINTR
from typethon import inout

__all__ = [
    "Place",
    "SSLCertVerificationError",
    "SSLError",
    "SocketFile",
    "TlsClient",
    "Wire",
    "default_limit",
    "error_told",
    "limit_told",
    "net_accept",
    "net_bind",
    "net_connect",
    "net_give",
    "net_listen",
    "net_open",
    "net_option",
    "net_shut",
    "net_told",
    "place_of",
    "set_default_limit",
    "wire_over",
]

LONGEST = 9223372036.0


def net_open(family: int, kind: int, proto: int) -> int: ...


def net_connect(file: int, host: str, parts: Raw[int]) -> int: ...


def net_bind(file: int, host: str, parts: Raw[int]) -> int: ...


def net_listen(file: int, backlog: int) -> int: ...


def net_shut(file: int, how: int) -> int: ...


def net_accept(file: int) -> int: ...


def net_where(file: int, of_peer: bool, parts: Raw[int]) -> str: ...


def net_option(file: int, level: int, name: int, value: int) -> int: ...


def net_told(file: int, level: int, name: int, into: Raw[int]) -> int: ...


def net_take_from(file: int, into: str, room: int, parts: Raw[int]) -> str: ...


def net_give(file: int, data: str, at: int, count: int) -> int: ...


def net_give_to(file: int, data: str, host: str, parts: Raw[int]) -> int: ...


def files_ready(into: Raw[int], count: int, millis: int) -> int: ...


def file_blocks(file: int, blocks: bool) -> int: ...


def monotonic() -> float: ...


def tls_client(verifies: bool, trusted: str) -> int: ...


def tls_client_end(client: int) -> None: ...


def tls_start(client: int, file: int, host: str, names: bool) -> int: ...


def tls_shake(session: int) -> int: ...


def tls_read(session: int, into: str, at: int, room: int) -> int: ...


def tls_write(session: int, data: str, at: int, count: int) -> int: ...


def tls_said(session: int, is_untrusted: bool) -> str: ...


def tls_end(session: int) -> None: ...


CUT = "[SSL: UNEXPECTED_EOF_WHILE_READING]"


class SSLError(OSError):
    @property
    def reason(self) -> str:
        return (self.strerror or "").partition("[SSL: ")[2].partition("]")[0]

    def __str__(self) -> str:
        return self.strerror or super().__str__()


class SSLCertVerificationError(SSLError, ValueError):
    @property
    def verify_message(self) -> str:
        return (self.strerror or "").partition("certificate verify failed: ")[2].partition(" (_ssl.c")[0]


class TlsClient:
    def __init__(self, verifies: bool, trusted: str) -> None:
        self.number: int = tls_client(verifies, trusted)
        if self.number == 0:
            raise SSLError(1, "[SSL] TLS needs OpenSSL, and its libssl library could not be loaded")
        if self.number < 0:
            self.number = 0
            raise SSLError(1, "[X509: NO_CERTIFICATE_OR_CRL_FOUND] no certificate or crl found (_ssl.c:4149)")

    def __del__(self: inout[Self]) -> None:
        if self.number != 0:
            tls_client_end(self.number)


class Defaults:
    def __init__(self) -> None:
        self.limit: float | None = None


DEFAULTS: Defaults = Defaults()


def default_limit() -> float | None:
    return DEFAULTS.limit


def set_default_limit(limit: float | None) -> None:
    global DEFAULTS
    DEFAULTS.limit = limit


def limit_told(seconds: int | float | None) -> float | None:
    if seconds is None:
        return None
    limit = float(seconds)
    if limit != limit:
        raise ValueError("Invalid value NaN (not a number)")
    if abs(limit) > LONGEST:
        raise OverflowError("timestamp out of range for C PyTime_t")
    if limit < 0:
        raise ValueError("Timeout value out of range")
    whole = limit * 1e9
    count = int(whole)
    return (count if count == whole else count + 1) / 1e9


class Place:
    def __init__(self, host: str, family: int, port: int = 0, flow: int = 0, scope: int = 0) -> None:
        self.host: str = host
        self.parts: Raw[int] = raw_new(6)
        for at, part in enumerate((family, port, flow, scope, 0, 0)):
            raw_put(self.parts, at, part)

    def __del__(self: inout[Self]) -> None:
        raw_free(self.parts)

    def at(self, part: int) -> int:
        return raw_at(self.parts, part)


def place_of(file: int, of_peer: bool) -> Place:
    place = Place("", 0)
    place.host = net_where(file, of_peer, place.parts)
    done(min(place.at(0), 0))
    return place


class Link:
    def __init__(self, file: int, limit: float | None) -> None:
        self.file: int = file
        self.limit: float | None = None
        self.tls: int = 0
        self.set_limit(limit)

    def __del__(self: inout[Self]) -> None:
        self.unsecure()
        if self.file >= 0:
            file_close(self.file)

    def unsecure(self: inout[Self]) -> None:
        tls, self.tls = self.tls, 0
        if tls != 0:
            tls_end(tls)

    def refused(self, code: int, writes: bool, until: float) -> bool:
        if code <= -1000:
            done(code + 1000)
        if code == -4:
            return False
        if code > -3:
            self.again(-EAGAIN, code == -2, until)
            return True
        said = tls_said(self.tls, code == -5)
        if code == -5:
            raise SSLCertVerificationError(1, said)
        if said.startswith(CUT) and not writes:
            return False
        raise SSLError(1, said)

    def secure(self: inout[Self], client: TlsClient, host: str, names: bool) -> None:
        self.tls = tls_start(client.number, self.file, host, names)
        if self.tls == 0:
            raise SSLError(1, "[SSL] the TLS session could not be created")
        until = self.until()
        while True:
            code = tls_shake(self.tls)
            if code > 0:
                return
            if code == 0 or not self.refused(code, True, until):
                raise SSLError(8, "[SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol (_ssl.c:1081)")

    def read(self, into: str, at: int, room: int, until: float) -> int:
        while True:
            code = file_read(self.file, into, at, room) if self.tls == 0 else tls_read(self.tls, into, at, room)
            if code >= 0:
                return code
            if self.tls == 0:
                self.again(code, False, until)
            elif not self.refused(code, False, until):
                return 0

    def write(self, data: str, at: int, size: int, until: float) -> int:
        while True:
            code = net_give(self.file, data, at, size) if self.tls == 0 else tls_write(self.tls, data, at, size)
            if code > 0 or size == 0:
                return code
            if self.tls == 0:
                self.again(code, True, until)
            elif not self.refused(min(code, -1), True, until):
                raise SSLError(8, "EOF occurred in violation of protocol (_ssl.c:2406)")

    def set_limit(self: inout[Self], limit: float | None) -> None:
        if (limit is None) != (self.limit is None):
            done(file_blocks(self.file, limit is None))
        self.limit = limit

    def until(self) -> float:
        limit = self.limit
        return 0.0 if limit is None else monotonic() + limit

    def waits(self, writes: bool, until: float) -> None:
        pair: Raw[int] = raw_new(2)
        raw_put(pair, 0, self.file)
        raw_put(pair, 1, 2 if writes else 1)
        left = -1 if self.limit is None else max(int((until - monotonic()) * 1000) + 1, 0)
        found = files_ready(pair, 2, left)
        raw_free(pair)
        if done(found) == 0:
            raise TimeoutError("timed out")

    def again(self, code: int, writes: bool, until: float) -> None:
        limit = self.limit
        if code != -EAGAIN or limit is None or limit == 0.0:
            done(code)
        self.waits(writes, until)


@handle
class Wire:
    def __init__(self, link: Cell[Link]) -> None:
        self.__link: Cell[Link] = link

    @property
    def file(self) -> int:
        return self.__link.at().file

    @property
    def limit(self) -> float | None:
        return self.__link.at().limit

    def set_limit(self, limit: float | None) -> None:
        self.__link.at().set_limit(limit)

    def let_go(self) -> int:
        self.__link.at().unsecure()
        file = self.__link.at().file
        self.__link.at().file = -1
        return file

    @property
    def is_secure(self) -> bool:
        return self.__link.at().tls != 0

    def secure(self, client: TlsClient, host: str, names: bool) -> None:
        self.__link.at().secure(client, host, names)

    def pull(self, into: str, at: int, room: int) -> int:
        return self.__link.at().read(into, at, room, self.until())

    def pull_from(self, into: str, room: int, flags: int) -> tuple[int, Place]:
        until = self.__link.at().until()
        limit = self.limit
        if room == 0 and limit is not None and limit > 0.0:
            self.__link.at().waits(False, until)
        while True:
            place = Place("", 0, flags)
            place.host = net_take_from(self.file, into, room, place.parts)
            count = place.at(4)
            if count >= 0:
                return count, place
            self.__link.at().again(count, False, until)

    def push(self, data: str, at: int, size: int, until: float) -> int:
        return self.__link.at().write(data, at, size, until)

    def until(self) -> float:
        return self.__link.at().until()

    def push_to(self, data: str, flags: int, place: Place) -> int:
        raw_put(place.parts, 4, flags)
        until = self.until()
        while True:
            count = net_give_to(self.file, data, place.host, place.parts)
            if count >= 0:
                return count
            self.__link.at().again(count, True, until)

    def reach(self, place: Place) -> int:
        found = net_connect(self.file, place.host, place.parts)
        if found not in (-EINPROGRESS, -EINTR) or self.limit == 0.0:
            return -found
        self.__link.at().waits(True, self.until())
        return error_told(self.file)

    def taken(self) -> int:
        until = self.until()
        while True:
            file = net_accept(self.file)
            if file >= 0:
                return file
            self.__link.at().again(file, False, until)


def error_told(file: int) -> int:
    code: Raw[int] = raw_new(1)
    found = net_told(file, 0xFFFF if sys.platform == "darwin" else 1, 4103 if sys.platform == "darwin" else 4, code)
    failed = raw_at(code, 0)
    raw_free(code)
    return -found if found < 0 else failed


def wire_over(file: int, limit: float | None) -> Wire:
    return Wire(cell(Link(file, limit)))


class SocketFile(OpenFile):
    def __init__(self, wire: Wire, how: str, buffering: int) -> None:
        super().__init__(None, how, buffering, False)
        self.is_closed = False
        self.wire: Wire | None = wire
        self.is_late: bool = False
        self.name = f"{wire.file}"
        self.shown = self.name

    def must_wire(self) -> Wire:
        wire = self.wire
        if wire is None:
            raise ValueError("I/O operation on closed file.")
        return wire

    def pull(self: inout[Self], into: str, at: int, room: int) -> int:
        if self.is_late:
            raise OSError("cannot read from timed out object")
        try:
            return self.must_wire().pull(into, at, room)
        except TimeoutError:
            self.is_late = True
            raise

    def push(self: inout[Self], data: str, at: int, count: int) -> int:
        wire = self.must_wire()
        return wire.push(data, at, count, wire.until())

    def move(self: inout[Self], by: int, whence: int) -> int:
        return -29

    def rest(self: inout[Self]) -> int:
        return 0

    def end(self: inout[Self]) -> int:
        self.wire = None
        return 0

    def number(self) -> int:
        wire = self.wire
        return -1 if wire is None else wire.file
