from typethon.libraries.asyncio.prelude import SYNC_HANDLE
from typethon.middle.limits import AS_INT, Kept, Waits
from typethon.middle.natives import Signatures
from typethon.middle.types import BOOL, FLOAT, INT, NONE, STR

H = SYNC_HANDLE
LISTENING: Signatures = {
    "heard_add": ((Kept(H),), NONE),
    "heard_open": ((H,), BOOL),
    "heard_take": ((H,), BOOL),
    "heard_remove": ((INT,), BOOL),
    "heard_clock": ((), FLOAT),
}
SPAWNING: Signatures = {
    "child_start": ((Kept(H), STR, STR, STR, INT), Waits(NONE)),
    "child_pipe": ((H, INT, H), BOOL),
    "child_done": ((H,), BOOL),
    "child_code": ((H,), INT),
    "child_pid": ((H,), INT),
    "child_signal": ((H, AS_INT), NONE),
}
LOOP, PROCESS = "AsyncioLoop", "AsyncioProcess"
MODES = {"PIPE": -1, "STDOUT": -2, "DEVNULL": -3}

LOOP_IMPORTS = "from collections.abc import Callable\n"

LOOP_SOURCE = """
async def ttw__asyncio_called(callback: own[Callable[[int], None]], number: int) -> None:
    callback(number)


async def ttw__asyncio_hearing(port: AsyncioPort, callback: own[Callable[[int], None]], number: int) -> None:
    while ttw__native_heard_open(port.h):
        if ttw__native_heard_take(port.h):
            asyncio.create_task(ttw__asyncio_called(callback, number))
        else:
            await port.wait(0)


class AsyncioLoop:
    def __init__(self) -> None:
        self.ttw__running: bool = True

    def is_running(self) -> bool:
        return self.ttw__running

    def is_closed(self) -> bool:
        return not self.ttw__running

    def time(self) -> float:
        return ttw__native_heard_clock()

    def add_signal_handler(self, sig: int, callback: own[Callable[[int], None]]) -> None:
        port = AsyncioPort(sig)
        ttw__native_heard_add(port.h)
        asyncio.create_task(ttw__asyncio_hearing(port, callback, sig))

    def remove_signal_handler(self, sig: int) -> bool:
        return ttw__native_heard_remove(sig)
"""

PROCESS_SOURCE = """
class AsyncioProcess:
    def __init__(self, *, ttw__port: AsyncioPort) -> None:
        self.ttw__port: AsyncioPort = ttw__port
        self.pid: int = ttw__native_child_pid(ttw__port.h)
        given = AsyncioPort(ttw__port.limit())
        out = AsyncioPort(ttw__port.limit())
        err = AsyncioPort(ttw__port.limit())
        feeds = ttw__native_child_pipe(ttw__port.h, 0, given.h)
        shows = ttw__native_child_pipe(ttw__port.h, 1, out.h)
        warns = ttw__native_child_pipe(ttw__port.h, 2, err.h)
        self.stdin: AsyncioStreamWriter | None = AsyncioStreamWriter(ttw__port=given) if feeds else None
        self.stdout: AsyncioStreamReader | None = AsyncioStreamReader(ttw__port=out) if shows else None
        self.stderr: AsyncioStreamReader | None = AsyncioStreamReader(ttw__port=err) if warns else None

    @property
    def returncode(self) -> int | None:
        if not ttw__native_child_done(self.ttw__port.h):
            return None
        return ttw__native_child_code(self.ttw__port.h)

    async def wait(self) -> int:
        while not ttw__native_child_done(self.ttw__port.h):
            await self.ttw__port.wait(1)
        return ttw__native_child_code(self.ttw__port.h)

    def send_signal(self, signal: int) -> None:
        if ttw__native_child_done(self.ttw__port.h):
            raise ProcessLookupError()
        ttw__native_child_signal(self.ttw__port.h, signal)

    def terminate(self) -> None:
        self.send_signal(15)

    def kill(self) -> None:
        self.send_signal(9)

    async def communicate(self, input: bytes | None = None) -> tuple[bytes, bytes]:
        given = b"" if input is None else input
        _, out, err = await asyncio.gather(
            ttw__asyncio_fed(self.stdin, given),
            ttw__asyncio_drained(self.stdout),
            ttw__asyncio_drained(self.stderr),
        )
        await self.wait()
        return out, err


async def ttw__asyncio_fed(writer: AsyncioStreamWriter | None, data: bytes) -> bytes:
    if writer is not None:
        writer.write(data)
        try:
            await writer.drain()
        except ConnectionError:
            pass
        writer.close()
    return b""


async def ttw__asyncio_drained(reader: AsyncioStreamReader | None) -> bytes:
    if reader is None:
        return b""
    return await reader.read()


def ttw__asyncio_stream_mode(given: int | None) -> int:
    if given is None:
        return 0
    if given == -1:
        return 1
    if given == -2:
        return 3
    if given == -3:
        return 2
    raise ValueError("a stream is PIPE, DEVNULL, STDOUT or None")


def ttw__asyncio_child_flags(stdin: int | None, stdout: int | None, stderr: int | None, session: bool) -> int:
    given = ttw__asyncio_stream_mode(stdin)
    flags = (ttw__asyncio_stream_mode(stdout) << 3) | (ttw__asyncio_stream_mode(stderr) << 5)
    if given == 1:
        flags |= 4
    if given == 2:
        flags |= 128
    if session:
        flags |= 256
    return flags


def ttw__asyncio_packed(items: list[str]) -> str:
    for item in items:
        if "\\x00" in item:
            raise ValueError("embedded null byte")
    return "\\x00".join(items)


async def ttw__asyncio_spawn(
    args: list[str],
    stdin: int | None,
    stdout: int | None,
    stderr: int | None,
    limit: int,
    cwd: str | None,
    env: dict[str, str] | None,
    start_new_session: bool,
) -> AsyncioProcess:
    if limit <= 0:
        raise ValueError("Limit cannot be <= 0")
    flags = ttw__asyncio_child_flags(stdin, stdout, stderr, start_new_session)
    pairs: list[str] = []
    if env is not None:
        flags |= 1
        for name, value in env.items():
            if "=" in name:
                raise ValueError("illegal environment variable name")
            pairs.append(name + "=" + value)
    if cwd is not None:
        flags |= 2
    where = "" if cwd is None else cwd
    home = AsyncioPort(limit)
    ttw__native_child_start(home.h, ttw__asyncio_packed(args), ttw__asyncio_packed(pairs), where, flags)
    await asyncio.sleep(0)
    return AsyncioProcess(ttw__port=home)
"""
