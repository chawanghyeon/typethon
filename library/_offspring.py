import sys
from typing import Self

from _children import Options, Settings, started, status_of
from _loop import READS, Hearer, Waiters, gather, sleep, watch
from _streams import LIMIT, StreamReader, StreamWriter, pipe_reader, pipe_writer
from typethon import inout

__all__ = ["Process", "create_subprocess_exec", "create_subprocess_shell"]


def child_file(pid: int) -> int: ...


def process_signal(of: int, signal: int, is_group: bool) -> int: ...


class Fate:
    def __init__(self, pid: int) -> None:
        self.pid: int = pid
        self.code: int | None = None
        self.ending: Waiters = Waiters()

    def look(self: inout[Self]) -> bool:
        if self.code is None:
            self.code = status_of(self.pid, False)
            if self.code is not None:
                self.ending.wake()
        return self.code is None


class Ending(Hearer):
    def __init__(self, fate: Cell[Fate], file: int) -> None:
        self.fate: Cell[Fate] = fate
        self.file: int = file

    def __del__(self: inout[Self]) -> None:
        if self.file >= 0:
            file_close(self.file)

    def heard(self: inout[Self], bits: int) -> bool:
        return self.fate.at().look()

    def over(self: inout[Self]) -> None:
        if self.fate.at().look():
            process_signal(self.fate.at().pid, 9, False)
            status_of(self.fate.at().pid, True)


@handle
class Process:
    def __init__(
        self, fate: Cell[Fate], stdin: StreamWriter | None, stdout: StreamReader | None, stderr: StreamReader | None
    ) -> None:
        self.__fate: Cell[Fate] = fate
        self.__in: StreamWriter | None = stdin
        self.__out: StreamReader | None = stdout
        self.__err: StreamReader | None = stderr

    @property
    @steady
    def stdin(self) -> StreamWriter | None:
        return self.__in

    @property
    @steady
    def stdout(self) -> StreamReader | None:
        return self.__out

    @property
    @steady
    def stderr(self) -> StreamReader | None:
        return self.__err

    @property
    def pid(self) -> int:
        return self.__fate.at().pid

    @property
    def returncode(self) -> int | None:
        return self.__fate.at().code

    async def wait(self) -> int:
        while True:
            code = self.__fate.at().code
            if code is not None:
                return code
            await self.__fate.at().ending.wait()

    def send_signal(self, signal: int) -> None:
        if self.__fate.at().code is not None:
            raise ProcessLookupError()
        if self.__fate.at().look():
            done(process_signal(self.__fate.at().pid, signal, False))

    def terminate(self) -> None:
        self.send_signal(15)

    def kill(self) -> None:
        self.send_signal(9)

    async def communicate(self, input: bytes | None = None) -> tuple[bytes, bytes]:
        _, out, err = await gather(fed(self.__in, input or b""), drained(self.__out), drained(self.__err))
        await self.wait()
        return out, err


async def fed(writer: StreamWriter | None, data: bytes) -> bytes:
    if writer is not None:
        writer.write(data)
        try:
            await writer.drain()
        except ConnectionError:
            pass
        writer.close()
    return b""


async def drained(reader: StreamReader | None) -> bytes:
    if reader is None:
        return b""
    return await reader.read()


async def begun(words: list[str], options: Options, limit: int) -> Process:
    if limit <= 0:
        raise ValueError("Limit cannot be <= 0")
    plan: Raw[int] = raw_new(5)
    try:
        pid = started(words, options, plan)
        ends = (raw_at(plan, 0), raw_at(plan, 1), raw_at(plan, 2))
    finally:
        raw_free(plan)
    fate = cell(Fate(pid))
    streams = options.streams
    given = pipe_writer(ends[0], limit) if streams[0] == -1 else None
    out = pipe_reader(ends[1], limit) if streams[1] == -1 else None
    err = pipe_reader(ends[2], limit) if streams[2] == -1 else None
    file = child_file(pid)
    if file >= 0:
        watch(file, READS, Ending(fate, file))
    elif fate.at().look():
        status = status_of(pid, True)
        fate.at().code = status
    await sleep(0)
    return Process(fate, given, out, err)


async def create_subprocess_exec(
    *program: AnyPath,
    stdin: int | TextIO | BinaryIO | None = None,
    stdout: int | TextIO | BinaryIO | None = None,
    stderr: int | TextIO | BinaryIO | None = None,
    limit: int = LIMIT,
    executable: AnyPath | None = None,
    cwd: AnyPath | None = None,
    env: Settings = None,
    start_new_session: bool = False,
    process_group: int | None = None,
) -> Process:
    options = Options(stdin, stdout, stderr)
    options.within(False, cwd, env)
    options.more(executable, 0, start_new_session, process_group)
    words: list[str] = []
    for word in program:
        words.append(fspath(word))
    if not words:
        raise TypeError("create_subprocess_exec() missing 1 required positional argument: 'program'")
    return await begun(words, options, limit)


async def create_subprocess_shell(
    cmd: str,
    stdin: int | TextIO | BinaryIO | None = None,
    stdout: int | TextIO | BinaryIO | None = None,
    stderr: int | TextIO | BinaryIO | None = None,
    limit: int = LIMIT,
    *,
    executable: AnyPath | None = None,
    cwd: AnyPath | None = None,
    env: Settings = None,
    start_new_session: bool = False,
    process_group: int | None = None,
) -> Process:
    options = Options(stdin, stdout, stderr)
    options.within(True, cwd, env)
    options.more(executable, 0, start_new_session, process_group)
    return await begun([cmd], options, limit)
