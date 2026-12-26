from typethon.libraries.asyncio.prelude import SYNC_HANDLE
from typethon.middle.limits import AS_SIGNED, port_of
from typethon.middle.natives import Signatures, native_table
from typethon.middle.types import BOOL, BYTES, INT, NONE, STR

H = SYNC_HANDLE
STREAMS_HEADER, LISTEN = "aio/streams.h", "aio/listen.h"
WIRES: Signatures = {
    "wire_connect": ((H, STR, port_of("connect")), NONE),
    "wire_idle": ((H,), NONE),
    "wire_input": ((H,), NONE),
    "wire_is": ((H, INT), BOOL),
    "wire_check": ((H,), NONE),
    "wire_held": ((H,), INT),
    "wire_unsent": ((H,), INT),
    "wire_find": ((H, BYTES, INT), INT),
    "wire_take": ((H, INT), BYTES),
    "wire_skip": ((H, INT), NONE),
    "wire_resume": ((H,), NONE),
    "wire_write": ((H, BYTES), NONE),
    "wire_end": ((H,), NONE),
    "wire_close": ((H,), NONE),
    "wire_abort": ((H,), NONE),
    "wire_host": ((H, BOOL), STR),
    "wire_port": ((H, BOOL), INT),
}
LISTENERS: Signatures = {
    "server_listen": ((H, STR, port_of("bind"), AS_SIGNED, INT), NONE),
    "server_is": ((H, INT), BOOL),
    "server_check": ((H,), NONE),
    "server_take": ((H, H), BOOL),
    "server_close": ((H,), NONE),
    "server_dismiss": ((H,), NONE),
    "server_finish": ((H,), NONE),
    "server_count": ((H,), INT),
    "server_host": ((H, INT), STR),
    "server_port": ((H, INT), INT),
}
NATIVES = {**native_table(WIRES, (STREAMS_HEADER,)), **native_table(LISTENERS, (LISTEN,))}
READER, WRITER, TRANSPORT = "AsyncioStreamReader", "AsyncioStreamWriter", "AsyncioTransport"
PROTOCOL = "AsyncioStreamReaderProtocol"
SERVER, SOCKET, PORT = "AsyncioServer", "AsyncioSocket", "AsyncioPort"
INCOMPLETE, OVERRUN = "AsyncioIncompleteReadError", "AsyncioLimitOverrunError"
STREAM_NAMES = {
    "StreamReader": READER,
    "StreamReaderProtocol": PROTOCOL,
    "StreamWriter": WRITER,
    "WriteTransport": TRANSPORT,
    "Transport": TRANSPORT,
    "AbstractServer": SERVER,
    "Server": SERVER,
    "IncompleteReadError": INCOMPLETE,
    "LimitOverrunError": OVERRUN,
}
CLASSES = (PORT, READER, PROTOCOL, WRITER, TRANSPORT, SERVER, SOCKET, INCOMPLETE, OVERRUN)
IMPORTS = "from typing import Self\n"

WAITING = """
class AsyncioPort:
    def __init__(self, limit: int) -> None:
        self.h: ttw__sync_handle = ttw__native_sync_new(limit, 0)

    def limit(self) -> int:
        return ttw__native_sync_get(self.h, 0)

    async def wait(self, queue: int) -> None:
        node = ttw__native_sync_waiter(self.h, queue)
        try:
            await ttw__native_sync_wait(node)
        finally:
            ttw__native_sync_remove(node)
"""

STREAMS = """
class AsyncioIncompleteReadError(EOFError):
    def __init__(self, partial: bytes, expected: int | None) -> None:
        wanted = "undefined" if expected is None else str(expected)
        super().__init__(f"{len(partial)} bytes read on a total of {wanted} expected bytes")
        self.partial: bytes = partial
        self.expected: int | None = expected


class AsyncioLimitOverrunError(Exception):
    def __init__(self, message: str, consumed: int) -> None:
        super().__init__(message)
        self.consumed: int = consumed


class AsyncioStreamReader:
    def __init__(self, port: AsyncioPort) -> None:
        self.port: AsyncioPort = port

    def at_eof(self) -> bool:
        return ttw__native_wire_is(self.port.h, 1) and ttw__native_wire_held(self.port.h) == 0

    async def more(self, caller: str) -> None:
        if ttw__native_sync_live(self.port.h, 0) > 0:
            raise RuntimeError(f"{caller}() called while another coroutine is already waiting for incoming data")
        ttw__native_wire_resume(self.port.h)
        await self.port.wait(0)
        ttw__native_wire_check(self.port.h)

    async def some(self, n: int) -> bytes:
        ttw__native_wire_check(self.port.h)
        if n > 0 and ttw__native_wire_held(self.port.h) == 0 and not ttw__native_wire_is(self.port.h, 1):
            await self.more("read")
        return ttw__native_wire_take(self.port.h, n)

    async def read(self, n: int = -1) -> bytes:
        if n >= 0:
            return await self.some(n)
        blocks: list[bytes] = []
        while True:
            block = await self.some(self.port.limit())
            if len(block) == 0:
                break
            blocks.append(block)
        return b"".join(blocks)

    async def readexactly(self, n: int) -> bytes:
        if n < 0:
            raise ValueError("readexactly size can not be less than zero")
        ttw__native_wire_check(self.port.h)
        while ttw__native_wire_held(self.port.h) < n:
            if ttw__native_wire_is(self.port.h, 1):
                held = ttw__native_wire_held(self.port.h)
                raise AsyncioIncompleteReadError(ttw__native_wire_take(self.port.h, held), n)
            await self.more("readexactly")
        return ttw__native_wire_take(self.port.h, n)

    async def readuntil(self, separator: bytes = b"\\n") -> bytes:
        size = len(separator)
        if size == 0:
            raise ValueError("Separator should be at least one-byte string")
        ttw__native_wire_check(self.port.h)
        start = 0
        while True:
            held = ttw__native_wire_held(self.port.h)
            if held - start >= size:
                at = ttw__native_wire_find(self.port.h, separator, start)
                if at >= 0:
                    break
                start = held + 1 - size
                if start > self.port.limit():
                    raise AsyncioLimitOverrunError("Separator is not found, and chunk exceed the limit", start)
            if ttw__native_wire_is(self.port.h, 1):
                raise AsyncioIncompleteReadError(ttw__native_wire_take(self.port.h, held), None)
            await self.more("readuntil")
        if at > self.port.limit():
            raise AsyncioLimitOverrunError("Separator is found, but chunk is longer than limit", at)
        return ttw__native_wire_take(self.port.h, at + size)

    async def readline(self) -> bytes:
        try:
            return await self.readuntil(b"\\n")
        except AsyncioIncompleteReadError as e:
            return e.partial
        except AsyncioLimitOverrunError as e:
            if ttw__native_wire_find(self.port.h, b"\\n", e.consumed) == e.consumed:
                ttw__native_wire_skip(self.port.h, e.consumed + 1)
            else:
                ttw__native_wire_skip(self.port.h, ttw__native_wire_held(self.port.h))
            raise ValueError(str(e))

    def __aiter__(self) -> Self:
        return self

    async def __anext__(self) -> bytes:
        line = await self.readline()
        if len(line) == 0:
            raise StopAsyncIteration
        return line


class AsyncioStreamReaderProtocol:
    def __init__(self, port: AsyncioPort) -> None:
        self.port: AsyncioPort = port


class AsyncioTransport:
    def __init__(self, port: AsyncioPort) -> None:
        self.port: AsyncioPort = port

    def write(self, data: bytes) -> None:
        ttw__native_wire_write(self.port.h, data)

    def write_eof(self) -> None:
        ttw__native_wire_end(self.port.h)

    def can_write_eof(self) -> bool:
        return True

    def close(self) -> None:
        ttw__native_wire_close(self.port.h)

    def abort(self) -> None:
        ttw__native_wire_abort(self.port.h)

    def is_closing(self) -> bool:
        return ttw__native_wire_is(self.port.h, 2)

    def get_write_buffer_size(self) -> int:
        return ttw__native_wire_unsent(self.port.h)

    def peername(self) -> tuple[str, int]:
        return ttw__native_wire_host(self.port.h, True), ttw__native_wire_port(self.port.h, True)

    def sockname(self) -> tuple[str, int]:
        return ttw__native_wire_host(self.port.h, False), ttw__native_wire_port(self.port.h, False)


class AsyncioStreamWriter:
    def __init__(self, port: AsyncioPort) -> None:
        self.port: AsyncioPort = port

    @property
    def transport(self) -> AsyncioTransport:
        return AsyncioTransport(self.port)

    def write(self, data: bytes) -> None:
        ttw__native_wire_write(self.port.h, data)

    def writelines(self, data: list[bytes]) -> None:
        ttw__native_wire_write(self.port.h, b"".join(data))

    def write_eof(self) -> None:
        ttw__native_wire_end(self.port.h)

    def can_write_eof(self) -> bool:
        return True

    def close(self) -> None:
        ttw__native_wire_close(self.port.h)

    def is_closing(self) -> bool:
        return ttw__native_wire_is(self.port.h, 2)

    async def wait_closed(self) -> None:
        while not ttw__native_wire_is(self.port.h, 3):
            await self.port.wait(1)
        ttw__native_wire_check(self.port.h)

    async def drain(self) -> None:
        if ttw__native_wire_is(self.port.h, 6):
            ttw__native_wire_check(self.port.h)
        if ttw__native_wire_is(self.port.h, 2):
            await asyncio.sleep(0)
        if ttw__native_wire_is(self.port.h, 3):
            raise ConnectionResetError("Connection lost")
        while ttw__native_wire_is(self.port.h, 4) and not ttw__native_wire_is(self.port.h, 3):
            await self.port.wait(1)
        ttw__native_wire_check(self.port.h)

    def peername(self) -> tuple[str, int]:
        return ttw__native_wire_host(self.port.h, True), ttw__native_wire_port(self.port.h, True)

    def sockname(self) -> tuple[str, int]:
        return ttw__native_wire_host(self.port.h, False), ttw__native_wire_port(self.port.h, False)
"""

SERVERS = """
class AsyncioSocket:
    def __init__(self, host: str, number: int) -> None:
        self.host: str = host
        self.number: int = number

    def getsockname(self) -> tuple[str, int]:
        return self.host, self.number


class AsyncioServer:
    def __init__(self, port: AsyncioPort) -> None:
        self.port: AsyncioPort = port

    @property
    def sockets(self) -> tuple[AsyncioSocket, ...]:
        found: list[AsyncioSocket] = []
        for i in range(ttw__native_server_count(self.port.h)):
            host, number = ttw__native_server_host(self.port.h, i), ttw__native_server_port(self.port.h, i)
            found.append(AsyncioSocket(host, number))
        return tuple(found)

    def is_serving(self) -> bool:
        return not ttw__native_server_is(self.port.h, 1)

    def close(self) -> None:
        ttw__native_server_close(self.port.h)

    def close_clients(self) -> None:
        ttw__native_server_dismiss(self.port.h)

    async def wait_closed(self) -> None:
        if ttw__native_server_is(self.port.h, 3):
            return
        while not ttw__native_server_is(self.port.h, 2):
            await self.port.wait(1)

    async def start_serving(self) -> None:
        await asyncio.sleep(0)

    async def serve_forever(self) -> None:
        if ttw__native_sync_get(self.port.h, 1) != 0:
            raise RuntimeError("server <Server> is already being awaited on serve_forever()")
        if ttw__native_server_is(self.port.h, 1):
            raise RuntimeError("server <Server sockets=()> is closed")
        ttw__native_sync_set(self.port.h, 1, 1)
        try:
            while not ttw__native_server_is(self.port.h, 1):
                await self.port.wait(1)
        except CancelledError:
            pass
        ttw__native_sync_set(self.port.h, 1, 0)
        ttw__native_server_close(self.port.h)
        ttw__native_server_finish(self.port.h)
        await self.wait_closed()
        raise CancelledError()

    async def accept(self) -> AsyncioPort | None:
        while True:
            wire = AsyncioPort(self.port.limit())
            if ttw__native_server_take(self.port.h, wire.h):
                return wire
            if ttw__native_server_is(self.port.h, 1):
                return None
            await self.port.wait(0)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        self.close()
        await self.wait_closed()


def ttw__asyncio_reader(limit: int) -> AsyncioStreamReader:
    if limit <= 0:
        raise ValueError("Limit cannot be <= 0")
    idle = AsyncioPort(limit)
    ttw__native_wire_idle(idle.h)
    return AsyncioStreamReader(idle)


def ttw__asyncio_protocol(reader: AsyncioStreamReader) -> AsyncioStreamReaderProtocol:
    return AsyncioStreamReaderProtocol(reader.port)


async def ttw__asyncio_read_input(
    protocol: AsyncioStreamReaderProtocol,
) -> tuple[AsyncioTransport, AsyncioStreamReaderProtocol]:
    ttw__native_wire_input(protocol.port.h)
    await asyncio.sleep(0)
    return AsyncioTransport(protocol.port), AsyncioStreamReaderProtocol(protocol.port)


async def ttw__asyncio_open(host: str, number: int, limit: int) -> tuple[AsyncioStreamReader, AsyncioStreamWriter]:
    if limit <= 0:
        raise ValueError("Limit cannot be <= 0")
    wire = AsyncioPort(limit)
    ttw__native_wire_connect(wire.h, host, number)
    while not ttw__native_wire_is(wire.h, 5):
        await wire.wait(1)
    ttw__native_wire_check(wire.h)
    return AsyncioStreamReader(wire), AsyncioStreamWriter(wire)


async def ttw__asyncio_listen(
    host: str | None, number: int, limit: int, backlog: int, reuse_address: bool, reuse_port: bool
) -> AsyncioServer:
    if limit <= 0:
        raise ValueError("Limit cannot be <= 0")
    home = AsyncioPort(limit)
    flags = (1 if reuse_address else 0) + (2 if reuse_port else 0)
    ttw__native_server_listen(home.h, "" if host is None else host, number, backlog, flags)
    while not ttw__native_server_is(home.h, 4):
        await home.wait(1)
    ttw__native_server_check(home.h)
    await asyncio.sleep(0)
    return AsyncioServer(home)
"""
