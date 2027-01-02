import sys
from collections.abc import Callable, Generator, Iterable
from typing import Literal, Self

from errno import EAGAIN, EINPROGRESS, EINTR, EMFILE, ENFILE
from os import unlink
from os.path import exists, isfile
from traceback import format_exception
from typethon import inout, own

from _hosts import Row, rows_asked, rows_known, rows_of, rows_told
from _loop import (
    CancelledError,
    ENDS,
    Hearer,
    READS,
    WRITES,
    Waiters,
    create_task,
    hear_later,
    sleep,
    unwatch,
    watch,
)
from _sockets import (
    Place,
    error_told,
    net_accept,
    net_bind,
    net_connect,
    net_give,
    net_listen,
    net_open,
    net_option,
    net_shut,
    place_of,
)

__all__ = [
    "LIMIT",
    "IncompleteReadError",
    "LimitOverrunError",
    "Line",
    "Server",
    "StreamReader",
    "StreamReaderProtocol",
    "StreamWriter",
    "Transport",
    "TransportSocket",
    "open_connection",
    "open_unix_connection",
    "pipe_connected",
    "pipe_reader",
    "pipe_writer",
    "start_server",
    "start_unix_server",
    "taken_over",
]

LIMIT = 65536
CHUNK = 16384
HIGH = 65536
LOW = 16384
V4 = 2
V6 = 30 if sys.platform == "darwin" else 10
UNIX = 1
STREAM = 1
SOCKETS = 0xFFFF if sys.platform == "darwin" else 1
REUSES_ADDRESS = 4 if sys.platform == "darwin" else 2
REUSES_PORT = 0x200 if sys.platform == "darwin" else 15
ONLY_V6 = 27 if sys.platform == "darwin" else 26

Unsaid = Literal["cipher", "compression", "peercert", "ssl_object", "sslcontext"]
Served = Callable[["StreamReader", "StreamWriter"], Generator[None, None, None]]


def file_share(file: int) -> int: ...


def file_blocks(file: int, blocks: bool) -> int: ...


class IncompleteReadError(EOFError):
    partial: bytes
    expected: int | None

    def __init__(self, partial: bytes, expected: int | None) -> None:
        wanted = "undefined" if expected is None else repr(expected)
        super().__init__(f"{len(partial)} bytes read on a total of {wanted} expected bytes")
        self.partial = partial
        self.expected = expected


class LimitOverrunError(Exception):
    consumed: int

    def __init__(self, message: str, consumed: int) -> None:
        super().__init__(message)
        self.consumed = consumed


class Inbox:
    def __init__(self) -> None:
        self.text: str = ""
        self.start: int = 0
        self.end: int = 0
        self.room: int = 0

    def size(self) -> int:
        return self.end - self.start

    def reserve(self: inout[Self], wanted: int) -> int:
        if self.start == self.end:
            self.start = 0
            self.end = 0
        if self.room - self.end < wanted:
            size = self.size()
            room = max(self.room, CHUNK)
            while room < size + wanted or room < size * 2:
                room *= 2
            fresh = raw_text_new(room)
            raw_text_fill(fresh, 0, self.text, self.start, size)
            self.text = fresh
            self.room = room
            self.start = 0
            self.end = size
        return self.room - self.end

    def add(self: inout[Self], data: bytes) -> None:
        size = len(data)
        self.reserve(size)
        raw_text_fill(self.text, self.end, data.held, 0, size)
        self.end += size

    def take(self: inout[Self], count: int) -> bytes:
        taken = bytes_new(self.text, self.start, count)
        self.start += count
        return bytes(taken)

    def find(self, part: bytes, start: int) -> int:
        if self.size() == 0:
            return -1
        known = raw_text_end(self.text, self.end, self.end)
        found = bytes_first(known, part.held, self.start + start, self.end)
        return found - self.start if found >= 0 else -1


class Line:
    def __init__(self, limit: int) -> None:
        if limit <= 0:
            raise ValueError("Limit cannot be <= 0")
        self.limit: int = limit
        self.file: int = -1
        self.number: int = 0
        self.is_pipe: bool = False
        self.reads: bool = True
        self.writes: bool = True
        self.inbox: Inbox = Inbox()
        self.is_full: bool = False
        self.has_end: bool = False
        self.is_ended: bool = False
        self.outbox: bytes = b""
        self.sent: int = 0
        self.more: list[bytes] = []
        self.unsent: int = 0
        self.ends: bool = False
        self.is_paused: bool = False
        self.is_reaching: bool = False
        self.is_reached: bool = False
        self.is_closing: bool = False
        self.is_lost: bool = False
        self.is_fresh: bool = False
        self.error: int = 0
        self.reading: Waiters = Waiters()
        self.settling: Waiters = Waiters()
        self.home: Cell[House] | None = None
        self.here: Place = Place("", 0)
        self.peer: Place = Place("", 0)

    def __del__(self: inout[Self]) -> None:
        if self.file >= 0:
            file_close(self.file)

    def checked(self) -> None:
        if self.error != 0:
            raise os_error(self.error, os_error_text(self.error), None)

    def fill(self: inout[Self], is_wanted: bool) -> None:
        is_first = is_wanted
        while self.file >= 0 and not self.is_ended and not self.is_closing:
            if not is_first and self.inbox.size() > 2 * self.limit:
                self.is_full = True
                return
            is_first = False
            room = self.inbox.reserve(CHUNK // 2)
            count = file_read(self.file, self.inbox.text, self.inbox.end, room)
            if count == -EAGAIN:
                return
            if count < 0:
                return self.lose(-count)
            if count == 0:
                self.is_ended = True
            self.inbox.end += count
            if count < room and not self.has_end:
                return

    def take(self: inout[Self], count: int) -> bytes:
        taken = self.inbox.take(count)
        if self.is_full and self.inbox.size() <= self.limit:
            self.is_full = False
            self.fill(False)
        return taken

    def give(self, data: bytes, at: int) -> int:
        size = len(data) - at
        if self.is_pipe:
            return file_write(self.file, data.held, at, size)
        return net_give(self.file, data.held, at, size)

    def write(self: inout[Self], data: bytes) -> None:
        if self.ends:
            raise RuntimeError("Cannot call write() after write_eof()")
        size = len(data)
        if self.is_lost or size == 0:
            return
        if self.unsent > 0:
            self.more.append(data)
            self.unsent += size
        else:
            self.outbox = data
            self.sent = 0
            self.unsent = size
            self.flush()
        if self.unsent > HIGH:
            self.is_paused = True

    def flush(self: inout[Self]) -> None:
        while self.unsent > 0:
            if self.sent == len(self.outbox):
                self.outbox = b"".join(self.more)
                self.more = []
                self.sent = 0
            count = self.give(self.outbox, self.sent)
            if count == -EAGAIN:
                break
            if count < 0:
                return self.lose(-count)
            self.sent += count
            self.unsent -= count
        if self.unsent == 0:
            self.outbox = b""
            self.sent = 0
            if self.is_closing or (self.ends and self.is_pipe):
                return self.lose(0)
            if self.ends:
                net_shut(self.file, 1)
        if self.is_paused and self.unsent <= LOW:
            self.is_paused = False
            self.settling.wake()

    def write_eof(self: inout[Self]) -> None:
        if self.ends or self.is_closing:
            return
        self.ends = True
        if self.is_pipe:
            self.close()
        elif self.unsent == 0:
            net_shut(self.file, 1)

    def close(self: inout[Self]) -> None:
        if self.is_closing:
            return
        self.is_closing = True
        self.is_fresh = self.is_pipe
        if self.unsent == 0:
            self.lose(0)

    def lose(self: inout[Self], error: int) -> None:
        if self.is_lost:
            return
        self.is_closing = True
        self.is_lost = True
        self.error = error
        self.is_ended = True
        self.outbox = b""
        self.more = []
        self.unsent = 0
        number, self.number = self.number, 0
        file, self.file = self.file, -1
        if file >= 0:
            file_close(file)
        self.reading.wake()
        self.settling.wake()
        home, self.home = self.home, None
        if home is not None:
            home.at().left(number)
        unwatch(number)

    def heard(self: inout[Self], bits: int) -> bool:
        if bits & ENDS != 0:
            self.has_end = True
        if self.is_reaching:
            self.is_reached = True
            self.settling.wake()
            return True
        if self.reads and bits & (READS | ENDS) != 0:
            self.fill(False)
            self.reading.wake()
        if self.writes and not self.is_lost:
            if self.unsent > 0:
                self.flush()
            elif bits & ENDS != 0 and not self.reads:
                self.lose(0)
        return not self.is_lost


class Ear(Hearer):
    def __init__(self, line: Cell[Line]) -> None:
        self.line: Cell[Line] = line

    def heard(self: inout[Self], bits: int) -> bool:
        return self.line.at().heard(bits)

    def over(self: inout[Self]) -> None:
        self.line.at().lose(0)


class Gate(Hearer):
    def __init__(self, waiters: Waiters) -> None:
        self.waiters: Waiters = waiters

    def heard(self: inout[Self], bits: int) -> bool:
        self.waiters.wake()
        return True


def taken_over(line: Cell[Line], file: int, bits: int) -> None:
    line.at().file = file
    done(file_blocks(file, False))
    line.at().reads = bits & READS != 0
    line.at().writes = bits & WRITES != 0
    line.at().number = watch(file, bits, Ear(line))


@handle
class StreamReader:
    def __init__(self, line: Cell[Line]) -> None:
        self.line: Cell[Line] = line

    def at_eof(self) -> bool:
        line = self.line.at()
        return line.is_ended and line.inbox.size() == 0

    def feed_data(self, data: bytes) -> None:
        self.line.at().inbox.add(data)
        self.line.at().reading.wake()

    def feed_eof(self) -> None:
        self.line.at().is_ended = True
        self.line.at().reading.wake()

    @inner
    async def filled(self, caller: str) -> None:
        waiters = self.line.at().reading
        if waiters.are_any():
            raise RuntimeError(f"{caller}() called while another coroutine is already waiting for incoming data")
        if self.line.at().is_full:
            self.line.at().is_full = False
            self.line.at().fill(True)
        else:
            await waiters.wait()
        self.line.at().checked()

    async def read(self, n: int = -1) -> bytes:
        self.line.at().checked()
        if n == 0:
            return b""
        if n < 0:
            blocks: list[bytes] = []
            while True:
                block = await self.read(self.line.at().limit)
                if len(block) == 0:
                    return b"".join(blocks)
                blocks.append(block)
        while self.line.at().inbox.size() == 0 and not self.line.at().is_ended:
            await self.filled("read")
        return self.line.at().take(min(n, self.line.at().inbox.size()))

    async def readexactly(self, n: int) -> bytes:
        if n < 0:
            raise ValueError("readexactly size can not be less than zero")
        self.line.at().checked()
        while self.line.at().inbox.size() < n:
            if self.line.at().is_ended:
                raise IncompleteReadError(self.line.at().take(self.line.at().inbox.size()), n)
            await self.filled("readexactly")
        return self.line.at().take(n)

    async def readuntil(self, separator: bytes = b"\n") -> bytes:
        size = len(separator)
        if size == 0:
            raise ValueError("Separator should be at least one-byte string")
        self.line.at().checked()
        limit = self.line.at().limit
        start = 0
        while True:
            held = self.line.at().inbox.size()
            if held - start >= size:
                at = self.line.at().inbox.find(separator, start)
                if at > limit:
                    raise LimitOverrunError("Separator is found, but chunk is longer than limit", at)
                if at >= 0:
                    return self.line.at().take(at + size)
                start = held + 1 - size
                if start > limit:
                    raise LimitOverrunError("Separator is not found, and chunk exceed the limit", start)
            if self.line.at().is_ended:
                raise IncompleteReadError(self.line.at().take(held), None)
            await self.filled("readuntil")

    async def readline(self) -> bytes:
        try:
            return await self.readuntil(b"\n")
        except IncompleteReadError as error:
            return error.partial
        except LimitOverrunError as error:
            held = self.line.at().inbox.size()
            is_found = self.line.at().inbox.find(b"\n", error.consumed) == error.consumed
            self.line.at().take(error.consumed + 1 if is_found else held)
            raise ValueError(str(error))

    def __aiter__(self) -> Self:
        return self

    async def __anext__(self) -> bytes:
        line = await self.readline()
        if len(line) == 0:
            raise StopAsyncIteration
        return line


def StreamReader__made(limit: int = LIMIT) -> StreamReader:
    return StreamReader(cell(Line(limit)))


def address_of(place: Place) -> tuple[str, int]:
    if place.at(0) not in (V4, V6):
        raise NotImplementedError("typethon gives the address of an IPv4 or IPv6 connection only")
    return place.host, place.at(1)


@handle
class TransportSocket:
    def __init__(self, file: int, here: Place) -> None:
        self.file: int = file
        self.kind: int = here.at(0)
        self.host: str = here.host
        self.port: int = here.at(1)

    @property
    def family(self) -> int:
        return self.kind

    def fileno(self) -> int:
        return self.file

    def getsockname(self) -> tuple[str, int]:
        return address_of(Place(self.host, self.kind, self.port))

    def setsockopt(self, level: int, optname: int, value: int) -> None:
        done(net_option(self.file, level, optname, value))


@handle
class Transport:
    def __init__(self, line: Cell[Line]) -> None:
        self.line: Cell[Line] = line

    def write(self, data: bytes) -> None:
        self.line.at().write(data)

    def write_eof(self) -> None:
        self.line.at().write_eof()

    def can_write_eof(self) -> bool:
        return True

    def close(self) -> None:
        self.line.at().close()

    def abort(self) -> None:
        self.line.at().lose(0)

    def is_closing(self) -> bool:
        return self.line.at().is_closing

    def get_write_buffer_size(self) -> int:
        return self.line.at().unsent

    def get_extra_info(self, name: Unsaid = "cipher", default: None = None) -> None:
        return None

    def get_extra_info__name_socket(self, name: str) -> TransportSocket:
        return TransportSocket(self.line.at().file, self.line.at().here)

    def get_extra_info__name_peername(self, name: str) -> tuple[str, int]:
        return address_of(self.line.at().peer)

    def get_extra_info__name_sockname(self, name: str) -> tuple[str, int]:
        return address_of(self.line.at().here)


@handle
class StreamWriter:
    def __init__(self, line: Cell[Line]) -> None:
        self.line: Cell[Line] = line

    @property
    def transport(self) -> Transport:
        return Transport(self.line)

    def write(self, data: bytes) -> None:
        self.line.at().write(data)

    def writelines(self, data: Iterable[bytes]) -> None:
        self.line.at().write(b"".join(data))

    def write_eof(self) -> None:
        self.line.at().write_eof()

    def can_write_eof(self) -> bool:
        return True

    def close(self) -> None:
        self.line.at().close()

    def is_closing(self) -> bool:
        return self.line.at().is_closing

    def get_extra_info(self, name: Unsaid = "cipher", default: None = None) -> None:
        return None

    def get_extra_info__name_socket(self, name: str) -> TransportSocket:
        return self.transport.get_extra_info__name_socket(name)

    def get_extra_info__name_peername(self, name: str) -> tuple[str, int]:
        return address_of(self.line.at().peer)

    def get_extra_info__name_sockname(self, name: str) -> tuple[str, int]:
        return address_of(self.line.at().here)

    async def wait_closed(self) -> None:
        if self.line.at().is_lost:
            await sleep(0)
        while not self.line.at().is_lost:
            await self.line.at().settling.wait()
        self.line.at().checked()

    async def drain(self) -> None:
        if self.line.at().reads:
            self.line.at().checked()
        if self.line.at().is_closing:
            await sleep(0)
            if self.line.at().is_fresh:
                self.line.at().is_fresh = False
                return
        while self.line.at().is_paused and not self.line.at().is_lost:
            await self.line.at().settling.wait()
        if self.line.at().is_lost:
            self.line.at().checked()
            raise ConnectionResetError("Connection lost")


@handle
class StreamReaderProtocol:
    def __init__(self, stream_reader: StreamReader) -> None:
        self.reader: StreamReader = stream_reader


def pipe_connected(protocol: StreamReaderProtocol, file: int) -> Transport:
    line = protocol.reader.line
    line.at().is_pipe = True
    if isfile(f"/dev/fd/{file}"):
        raise ValueError("Pipe transport is for pipes/sockets only.")
    taken_over(line, done(file_share(file)), READS)
    return Transport(line)


class House:
    def __init__(self, serve: own[Served], limit: int, backlog: int) -> None:
        self.serve: Served = serve
        self.limit: int = limit
        self.backlog: int = backlog
        self.files: list[int] = []
        self.numbers: list[int] = []
        self.lines: dict[int, Cell[Line]] = {}
        self.is_serving: bool = False
        self.is_closed: bool = False
        self.is_awaited: bool = False
        self.leaving: Waiters = Waiters()

    def __del__(self: inout[Self]) -> None:
        for file in self.files:
            file_close(file)

    def left(self: inout[Self], number: int) -> None:
        self.lines.pop(number, None)
        if self.is_closed and not self.lines:
            self.leaving.wake()

    def close(self: inout[Self]) -> None:
        self.is_closed = True
        self.is_serving = False
        for number in exchanged(self.numbers, []):
            unwatch(number)
        for file in exchanged(self.files, []):
            file_close(file)
        if not self.lines:
            self.leaving.wake()


def served(answer: own[Generator[None, None, None]], writer: StreamWriter) -> Generator[None, None, None]:
    try:
        while answer.step():
            yield
    except Exception as error:
        sys.stdout.flush()
        sys.stderr.write("Unhandled exception in client_connected_cb\n" + "".join(format_exception(error)))
        writer.close()


def welcomed(home: Cell[House], file: int) -> None:
    line = cell(Line(home.at().limit))
    line.at().here = place_of(file, False)
    try:
        line.at().peer = place_of(file, True)
    except OSError:
        file_close(file)
        return
    net_option(file, 6, 1, 1)
    taken_over(line, file, READS | WRITES)
    line.at().home = home
    home.at().lines[line.at().number] = line
    writer = StreamWriter(line)
    answer = home.at().serve(StreamReader(line), writer)
    create_task(served(answer, writer))


class Door(Hearer):
    def __init__(self, home: Cell[House], file: int) -> None:
        self.home: Cell[House] = home
        self.file: int = file
        self.number: int = 0

    def heard(self: inout[Self], bits: int) -> bool:
        while not self.home.at().is_closed:
            file = net_accept(self.file)
            if file >= 0:
                welcomed(self.home, file)
            elif file in (-EMFILE, -ENFILE):
                sys.stderr.write("socket.accept() out of system resource\n")
                create_task(hear_later(self.number))
                return True
            elif file == -EAGAIN:
                return True
        return False

    def over(self: inout[Self]) -> None:
        self.home.at().close()


@handle
class Server:
    def __init__(self, home: Cell[House]) -> None:
        self.home: Cell[House] = home

    @property
    def sockets(self) -> tuple[TransportSocket, ...]:
        found: list[TransportSocket] = []
        for file in self.home.at().files:
            found.append(TransportSocket(file, place_of(file, False)))
        return tuple(found)

    def is_serving(self) -> bool:
        return self.home.at().is_serving

    def close(self) -> None:
        self.home.at().close()

    def close_clients(self) -> None:
        for line in list(self.home.at().lines.values()):
            line.at().close()

    def abort_clients(self) -> None:
        for line in list(self.home.at().lines.values()):
            line.at().lose(0)

    async def wait_closed(self) -> None:
        while not self.home.at().is_closed or self.home.at().lines:
            await self.home.at().leaving.wait()

    @inner
    def start(self) -> None:
        if self.home.at().is_serving or self.home.at().is_closed:
            return
        self.home.at().is_serving = True
        for file in self.home.at().files.copy():
            done(net_listen(file, self.home.at().backlog))
            number = watch(file, READS, Door(self.home, file))
            self.home.at().numbers.append(number)

    async def start_serving(self) -> None:
        self.start()
        await sleep(0)

    @inner
    def shown(self) -> str:
        names = [f"<asyncio.TransportSocket fd={file}>" for file in self.home.at().files]
        return f"server <Server sockets=({', '.join(names)}{',' if len(names) == 1 else ''})>"

    async def serve_forever(self) -> None:
        if self.home.at().is_awaited:
            raise RuntimeError(f"{self.shown()} is already being awaited on serve_forever()")
        if self.home.at().is_closed:
            raise RuntimeError(f"{self.shown()} is closed")
        self.start()
        self.home.at().is_awaited = True
        try:
            while not self.home.at().is_closed:
                await self.home.at().leaving.wait()
        finally:
            self.home.at().is_awaited = False
            self.close()
            self.close_clients()
            await self.wait_closed()
        raise CancelledError()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        self.close()
        await self.wait_closed()


async def rows_for(host: str | None, port: int | str | None, family: int, flags: int) -> list[Row]:
    service = "" if port is None else str(port)
    if host is None:
        return rows_of(host, service, family, STREAM, 0, flags)
    known = rows_known(host, service, family, STREAM, 0, flags)
    if known:
        return known
    line = cell(Line(1 << 40))
    taken_over(line, rows_asked(host, service, family, STREAM, 0, flags), READS)
    try:
        while not line.at().is_ended:
            await line.at().reading.wait()
    finally:
        line.at().lose(0)
    told = line.at().inbox.take(line.at().inbox.size()).decode("utf-8", "replace")
    code, _, rest = told.partition("\n")
    return rows_told(int(code), rest)


def shown_place(place: Place) -> str:
    if place.at(0) == V6:
        return f"({place.host!r}, {place.at(1)}, {place.at(2)}, {place.at(3)})"
    return f"({place.host!r}, {place.at(1)})" if place.at(0) == V4 else repr(place.host)


async def reach(line: Cell[Line], place: Place, source: Place | None) -> OSError | None:
    file = done(net_open(place.at(0), STREAM, 0))
    line.at().file = file
    done(file_blocks(file, False))
    if source is not None:
        found = net_bind(file, source.host, source.parts)
        if found < 0:
            said = os_error(-found, os_error_text(-found), None)
            text = f"error while attempting to bind on address {shown_place(source)}: {str(said).lower()}"
            return os_error(-found, text, None)
    found = net_connect(file, place.host, place.parts)
    if found in (-EINPROGRESS, -EINTR):
        line.at().is_reaching = True
        taken_over(line, file, READS | WRITES)
        while not line.at().is_reached:
            await line.at().settling.wait()
        line.at().is_reaching = False
        found = -error_told(file)
        if found < 0:
            return os_error(-found, f"Connect call failed {shown_place(place)}", None)
    elif found < 0:
        return os_error(-found, os_error_text(-found), None)
    else:
        taken_over(line, file, READS | WRITES)
    line.at().here = place_of(file, False)
    line.at().peer = Place(place.host, place.at(0), place.at(1))
    if place.at(0) != UNIX:
        net_option(file, 6, 1, 1)
    line.at().fill(False)
    return None


async def reached(place: Place, source: Place | None, limit: int) -> Cell[Line] | OSError:
    line = cell(Line(limit))
    try:
        error = await reach(line, place, source)
    except BaseException:
        line.at().lose(0)
        raise
    if error is None:
        return line
    line.at().lose(0)
    return error


async def open_connection(
    host: str | None = None,
    port: int | str | None = None,
    *,
    limit: int = LIMIT,
    family: int = 0,
    flags: int = 0,
    local_addr: tuple[str, int] | None = None,
) -> tuple[StreamReader, StreamWriter]:
    if limit <= 0:
        raise ValueError("Limit cannot be <= 0")
    if host is None and port is None:
        raise ValueError("host and port was not specified and no sock specified")
    rows = await rows_for(host, port, family, flags)
    source: Place | None = None
    if local_addr is not None:
        source = (await rows_for(local_addr[0], local_addr[1], family, flags))[0].place()
    errors: list[OSError] = []
    for row in rows:
        found = await reached(row.place(), source, limit)
        if isinstance(found, OSError):
            errors.append(found)
        else:
            return StreamReader(found), StreamWriter(found)
    if len({str(error) for error in errors}) == 1:
        raise errors.pop(0)
    raise OSError(f"Multiple exceptions: {', '.join([str(error) for error in errors])}")


async def open_unix_connection(path: AnyPath, *, limit: int = LIMIT) -> tuple[StreamReader, StreamWriter]:
    place = Place(fspath(path), UNIX)
    found = await reached(place, None, limit)
    if isinstance(found, OSError):
        raise found
    else:
        return StreamReader(found), StreamWriter(found)


def bound(place: Place, reuse_address: bool, reuse_port: bool) -> int:
    file = net_open(place.at(0), STREAM, 0)
    if file < 0:
        return -1
    if reuse_address:
        net_option(file, SOCKETS, REUSES_ADDRESS, 1)
    if reuse_port:
        net_option(file, SOCKETS, REUSES_PORT, 1)
    if place.at(0) == V6:
        net_option(file, 41, ONLY_V6, 1)
    file_blocks(file, False)
    found = net_bind(file, place.host, place.parts)
    if found < 0:
        file_close(file)
        said = os_error(-found, os_error_text(-found), None)
        text = f"error while attempting to bind on address {shown_place(place)}: {str(said).lower()}"
        raise os_error(-found, text, None)
    return file


async def start_server(
    client_connected_cb: own[Served],
    host: str | list[str] | None = None,
    port: int | str | None = None,
    *,
    limit: int = LIMIT,
    family: int = 0,
    flags: int = 1,
    backlog: int = 100,
    reuse_address: bool | None = None,
    reuse_port: bool | None = None,
    start_serving: bool = True,
) -> Server:
    if limit <= 0:
        raise ValueError("Limit cannot be <= 0")
    if host is None and port is None:
        raise ValueError("Neither host/port nor sock were specified")
    hosts: list[str | None] = []
    if isinstance(host, list):
        for one in host:
            hosts.append(one)
    else:
        hosts.append(host or None)
    home = cell(House(client_connected_cb, limit, backlog))
    seen: set[str] = set()
    for asked in hosts:
        for row in await rows_for(asked, port, family, flags):
            place = row.place()
            if shown_place(place) not in seen:
                seen.add(shown_place(place))
                file = bound(place, reuse_address is not False, reuse_port is True)
                if file >= 0:
                    home.at().files.append(file)
    server = Server(home)
    if start_serving:
        server.start()
    await sleep(0)
    return server


async def start_unix_server(
    client_connected_cb: own[Served],
    path: AnyPath,
    *,
    limit: int = LIMIT,
    backlog: int = 100,
    start_serving: bool = True,
) -> Server:
    if limit <= 0:
        raise ValueError("Limit cannot be <= 0")
    place = Place(fspath(path), UNIX)
    if exists(place.host) and not isfile(place.host):
        unlink(place.host)
    home = cell(House(client_connected_cb, limit, backlog))
    home.at().files.append(bound(place, False, False))
    server = Server(home)
    if start_serving:
        server.start()
    await sleep(0)
    return server


def pipe_reader(file: int, limit: int) -> StreamReader:
    line = cell(Line(limit))
    line.at().is_pipe = True
    taken_over(line, file, READS)
    return StreamReader(line)


def pipe_writer(file: int, limit: int) -> StreamWriter:
    line = cell(Line(limit))
    line.at().is_pipe = True
    taken_over(line, file, WRITES)
    return StreamWriter(line)
