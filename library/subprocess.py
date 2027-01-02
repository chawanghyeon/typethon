from time import monotonic, sleep
from typing import IO, Literal, Self

from typethon import Raw, inout, own

from _environ import Environ
from _signals import signal_shown
from os import waitstatus_to_exitcode
from os.path import isdir

__all__ = [
    "DEVNULL",
    "PIPE",
    "STDOUT",
    "CalledProcessError",
    "CompletedProcess",
    "Popen",
    "SubprocessError",
    "TimeoutExpired",
    "call",
    "check_call",
    "check_output",
    "getoutput",
    "getstatusoutput",
    "run",
]
__lacks__ = {
    "list2cmdline": "it writes a command line of Windows; write `shlex.join(words)`",
}

PIPE = -1
STDOUT = -2
DEVNULL = -3
INHERITED = -4
CHUNK = 65536
SHELL = "/bin/sh"

Words = str | list[AnyPath] | list[str] | tuple[str, ...]
Kept = str | list[str] | tuple[str, ...]
Stream = int | TextIO | BinaryIO | None
Settings = dict[str, str] | Environ | None
Coding = tuple[str, str]


def child_start(words: str, pairs: str, folder: str, plan: Raw[int]) -> int: ...


def child_wait(of: int, blocks: bool, into: Raw[int]) -> int: ...


def process_signal(of: int, signal: int, is_group: bool) -> int: ...


def files_ready(into: Raw[int], count: int, millis: int) -> int: ...


def file_blocks(file: int, blocks: bool) -> int: ...


def kept(args: Kept) -> Kept:
    if isinstance(args, str):
        return args
    return args.copy() if isinstance(args, list) else args


class SubprocessError(Exception):
    pass


class CalledProcessError(SubprocessError):
    returncode: int
    cmd: Kept
    output: str | bytes | None
    stdout: str | bytes | None
    stderr: str | bytes | None

    def __init__(
        self,
        returncode: int,
        cmd: Kept,
        output: str | bytes | None = None,
        stderr: str | bytes | None = None,
    ) -> None:
        name = signal_shown(-returncode) if returncode < 0 else None
        if name is not None:
            how = f"died with {name}."
        elif returncode < 0:
            how = f"died with unknown signal {-returncode}."
        else:
            how = f"returned non-zero exit status {returncode}."
        self._BaseException__text = f"Command '{cmd}' {how}"
        self._BaseException__quoted = f"({returncode}, {cmd!r})"
        self.returncode = returncode
        self.cmd = kept(cmd)
        self.output = output
        self.stdout = output
        self.stderr = stderr


def failed_with(code: int, cmd: Kept, out: str | bytes | None, err: str | bytes | None) -> CalledProcessError:
    made = CalledProcessError(code, cmd, out, err)
    made._BaseException__quoted = f"({code}, {cmd!r}, {out!r}, {err!r})"
    return made


class TimeoutExpired(SubprocessError):
    cmd: Kept
    timeout: float
    output: bytes | None
    stdout: bytes | None
    stderr: bytes | None

    def __init__(self, cmd: Kept, timeout: float, output: bytes | None = None, stderr: bytes | None = None) -> None:
        self._BaseException__text = f"Command '{cmd}' timed out after {timeout} seconds"
        self._BaseException__quoted = f"({cmd!r}, {timeout})"
        self.cmd = kept(cmd)
        self.timeout = timeout
        self.output = output
        self.stdout = output
        self.stderr = stderr


class CompletedProcess[T: (str, bytes)]:
    args: Kept
    returncode: int

    def __init__(self, args: Kept, returncode: int, stdout: T | None = None, stderr: T | None = None) -> None:
        self.args = kept(args)
        self.returncode = returncode
        self.__out: T | None = stdout
        self.__err: T | None = stderr

    @property
    def stdout(self) -> T:
        out = self.__out
        if out is None:
            raise ValueError("stdout was not captured: give `capture_output=True` or `stdout=subprocess.PIPE`")
        return out

    @property
    def stderr(self) -> T:
        err = self.__err
        if err is None:
            raise ValueError("stderr was not captured: give `capture_output=True` or `stderr=subprocess.PIPE`")
        return err

    def check_returncode(self) -> None:
        if self.returncode != 0:
            raise failed_with(self.returncode, self.args, self.__out, self.__err)

    def __repr__(self) -> str:
        out, err = self.__out, self.__err
        shown = f"CompletedProcess(args={self.args!r}, returncode={self.returncode!r}"
        if out is not None:
            shown += f", stdout={out!r}"
        if err is not None:
            shown += f", stderr={err!r}"
        return f"{shown})"


class Options:
    def __init__(self, stdin: Stream, stdout: Stream, stderr: Stream) -> None:
        self.streams: tuple[int, int, int] = (number_of(stdin), number_of(stdout), number_of(stderr))
        self.executable: str = ""
        self.shell: bool = False
        self.folder: str | None = None
        self.pairs: str | None = None
        self.buffering: int = -1
        self.has_session: bool = False
        self.group: int | None = None
        self.coding: Coding = ("utf-8", "strict")

    def within(self: inout[Self], shell: bool, cwd: AnyPath | None, env: Settings) -> None:
        self.shell = shell
        if cwd is not None:
            self.folder = without_null(fspath(cwd))
        if env is None:
            return
        pairs: list[str] = []
        known = env if isinstance(env, dict) else env.copy()
        for key, value in known.items():
            if "=" in key:
                raise ValueError("illegal environment variable name")
            pairs.append(without_null(f"{key}={value}"))
        self.pairs = "\0".join(pairs)

    def more(
        self: inout[Self], executable: AnyPath | None, buffering: int, has_session: bool, group: int | None
    ) -> None:
        self.executable = "" if executable is None else without_null(fspath(executable))
        self.buffering = buffering
        self.has_session = has_session
        self.group = group


def without_null(text: str) -> str:
    if "\0" in text:
        raise ValueError("embedded null byte")
    return text


def number_of(stream: Stream) -> int:
    if stream is None:
        return INHERITED
    return stream if isinstance(stream, int) else stream.fileno()


def kept_words(args: Words) -> Kept:
    if isinstance(args, str):
        return args
    if isinstance(args, tuple):
        return args
    words: list[str] = []
    if isinstance(args, list[str]):
        words.extend(args)
    else:
        for word in args:
            words.append(fspath(word))
    return words


def words_of(args: Kept, options: Options) -> list[str]:
    words: list[str] = [SHELL, "-c"] if options.shell else []
    if isinstance(args, str):
        words.append(args)
    elif isinstance(args, tuple):
        words.extend(args)
    else:
        words.extend(args)
    words.insert(0, options.executable or words[0])
    if options.executable != "" and options.shell:
        words[1] = options.executable
    for word in words:
        without_null(word)
    return words


def started(args: Kept, options: Options, plan: Raw[int]) -> int:
    words = words_of(args, options)
    streams = options.streams
    folder, pairs, group = options.folder, options.pairs, options.group
    flags = (0 if pairs is None else 1) | (0 if folder is None else 2)
    flags |= (4 if options.has_session else 0) | (0 if group is None else 8)
    for at, number in enumerate([streams[0], streams[1], streams[2], flags, group or 0]):
        raw_put(plan, at, number)
    pid = child_start("\0".join(words), pairs or "", folder or "", plan)
    if pid < 0:
        name = words[0] if folder is None or isdir(folder) else folder
        raise os_error(-pid, os_error_text(-pid), name if raw_at(plan, 3) == 1 else None)
    return pid


def millis_of(seconds: float) -> int:
    if seconds != seconds:
        raise ValueError("cannot convert float NaN to integer")
    if seconds == float("inf"):
        raise OverflowError("cannot convert float infinity to integer")
    if seconds >= 9223372036.854775807:
        raise OverflowError("timestamp out of range for C PyTime_t")
    if seconds > 2147483.647:
        raise OverflowError("timeout is too large")
    return 0 if seconds <= 0.0 else int(seconds * 1000.0) + 1


def opened[T: (str, bytes)](like: T, file: int, mode: str, buffering: int, coding: Coding) -> IO[T]:
    raw = OpenFile(file, mode, buffering, True)
    if isinstance(like, str):
        return TextIO(cell(raw), mode, coding[0], coding[1], None, buffering == 1)
    else:
        return BinaryIO(raw, mode)


def read_as[T: (str, bytes)](like: T, data: bytes, coding: Coding) -> T:
    if isinstance(like, str):
        return data.decode(coding[0], coding[1]).replace("\r\n", "\n").replace("\r", "\n")
    else:
        return data


def sent_as[T: (str, bytes)](data: T, coding: Coding) -> bytes:
    if isinstance(data, str):
        return data.encode(coding[0], coding[1])
    else:
        return data


class Talk:
    def __init__(self) -> None:
        self.has_begun: bool = False
        self.unsent: bytes = b""
        self.sent: int = 0
        self.out: bytearray = bytearray()
        self.err: bytearray = bytearray()

    def send(self: inout[Self], file: int) -> bool:
        try:
            self.sent += done(file_write(file, self.unsent.held, self.sent, len(self.unsent) - self.sent))
        except BrokenPipeError:
            return False
        except BlockingIOError:
            return True
        return self.sent < len(self.unsent)


def taken(into: inout[bytearray], file: int) -> bool:
    size = len(into)
    into.reserve(size + CHUNK)
    count = done(file_read(file, into.text, size, into.room - size))
    into.size = size + count
    return count > 0


class Left:
    def __init__(self) -> None:
        self.pids: list[int] = []


left = Left()


def status_of(pid: int, blocks: bool) -> int | None:
    into: Raw[int] = raw_new(1)
    raw_put(into, 0, 0)
    found = child_wait(pid, blocks, into)
    status = raw_at(into, 0)
    raw_free(into)
    if found == -4:
        heed_interrupt()
        return status_of(pid, blocks)
    if found == 0:
        return None
    return waitstatus_to_exitcode(status) if found > 0 else 0


def reap_left() -> None:
    if len(left.pids) > 0:
        left.pids = [pid for pid in left.pids if status_of(pid, False) is None]


class Popen[T: (str, bytes)]:
    args: Kept
    pid: int
    returncode: int | None
    stdin: IO[T] | None
    stdout: IO[T] | None
    stderr: IO[T] | None

    def __init__(self, args: Words, options: Options, like: own[T]) -> None:
        reap_left()
        words = kept_words(args)
        ends: Raw[int] = raw_new(5)
        try:
            self.pid = started(words, options, ends)
            self.stdin = end_of(like, raw_at(ends, 0), "w", options)
            self.stdout = end_of(like, raw_at(ends, 1), "r", options)
            self.stderr = end_of(like, raw_at(ends, 2), "r", options)
        finally:
            raw_free(ends)
        self.args = words
        self.returncode = None
        self.__like: T = like
        self.__coding: Coding = options.coding
        self.__talk: Talk = Talk()

    def __del__(self: inout[Self]) -> None:
        if self.returncode is None and self.poll() is None:
            left.pids.append(self.pid)

    def __repr__(self) -> str:
        text = f"<Popen: returncode: {self.returncode} args: {self.args!r}>"
        return text if len(text) <= 80 else f"{text[:76]}...>"

    def __enter__(self) -> Self:
        return self

    def __exit__(self: inout[Self], *exc: object) -> None:
        self.__close_read()
        try:
            into = self.stdin
            if into is not None:
                into.close()
        finally:
            self.wait()

    def __close_read(self: inout[Self], has_out: bool = True, has_err: bool = True) -> None:
        out = self.stdout
        if has_out and out is not None:
            out.close()
        err = self.stderr
        if has_err and err is not None:
            err.close()

    def poll(self: inout[Self]) -> int | None:
        if self.returncode is None:
            self.returncode = status_of(self.pid, False)
        return self.returncode

    def wait(self: inout[Self], timeout: float | None = None) -> int:
        known = self.returncode
        if known is not None:
            return known
        if timeout is None:
            found = status_of(self.pid, True)
        else:
            found = self.__waited(timeout)
        self.returncode = found
        return 0 if found is None else found

    def __waited(self, timeout: float) -> int:
        end = monotonic() + timeout
        pause = 0.0005
        while True:
            found = status_of(self.pid, False)
            if found is not None:
                return found
            rest = end - monotonic()
            if rest <= 0.0:
                raise TimeoutExpired(self.args, timeout)
            pause = min(pause * 2.0, rest, 0.05)
            sleep(pause)

    def communicate(self: inout[Self], input: T | None = None, timeout: float | None = None) -> tuple[T, T]:
        if self.__talk.has_begun and input is not None and len(input) > 0:
            raise ValueError("Cannot send input after starting communication")
        if timeout is None and not self.__talk.has_begun and self.stdin is None:
            if self.stdout is None or self.stderr is None:
                whole = self.__read_out(), self.__read_err()
                self.__close_read()
                self.wait()
                return whole
        if not self.__talk.has_begun:
            self.__begin(b"" if input is None else sent_as(input, self.__coding))
        start = monotonic()
        self.__exchange(timeout, start)
        self.wait(None if timeout is None else timeout - (monotonic() - start))
        self.__close_read()
        out = read_as(self.__like, self.__talk.out.seen(), self.__coding)
        return out, read_as(self.__like, self.__talk.err.seen(), self.__coding)

    def __read_out(self: inout[Self]) -> T:
        out = self.stdout
        return read_as(self.__like, b"", self.__coding) if out is None else out.read()

    def __read_err(self: inout[Self]) -> T:
        err = self.stderr
        return read_as(self.__like, b"", self.__coding) if err is None else err.read()

    def __begin(self: inout[Self], data: own[bytes]) -> None:
        self.__talk.has_begun = True
        self.__talk.unsent = data
        into = self.stdin
        if into is not None and not into.closed:
            try:
                into.flush()
            except BrokenPipeError:
                pass
            file_blocks(into.fileno(), False)

    def __exchange(self: inout[Self], timeout: float | None, start: float) -> None:
        files: Raw[int] = raw_new(6)
        try:
            while self.__asked(files):
                rest = -1 if timeout is None else millis_of(timeout - (monotonic() - start))
                found = done(files_ready(files, 6, rest))
                if found > 0:
                    self.__moved(files)
                if timeout is not None and monotonic() - start >= timeout:
                    raise TimeoutExpired(self.args, timeout, self.__talk.out.seen(), self.__talk.err.seen())
        finally:
            raw_free(files)

    def __asked(self: inout[Self], files: Raw[int]) -> bool:
        if self.__talk.sent == len(self.__talk.unsent):
            self.__close_fed()
        ends = (open_end(self.stdin), open_end(self.stdout), open_end(self.stderr))
        for at, file in enumerate([ends[0], ends[1], ends[2]]):
            raw_put(files, at * 2, file)
            raw_put(files, at * 2 + 1, 2 if at == 0 else 1)
        return max(ends[0], ends[1], ends[2]) >= 0

    def __moved(self: inout[Self], files: Raw[int]) -> None:
        if raw_at(files, 1) == 1 and not self.__talk.send(raw_at(files, 0)):
            self.__close_fed()
        if raw_at(files, 3) == 1 and not taken(self.__talk.out, raw_at(files, 2)):
            self.__close_read(has_err=False)
        if raw_at(files, 5) == 1 and not taken(self.__talk.err, raw_at(files, 4)):
            self.__close_read(has_out=False)

    def __close_fed(self: inout[Self]) -> None:
        try:
            into = self.stdin
            if into is not None:
                into.close()
        except BrokenPipeError:
            pass

    def send_signal(self: inout[Self], sig: int) -> None:
        if self.poll() is None:
            process_signal(self.pid, sig, False)

    def terminate(self: inout[Self]) -> None:
        self.send_signal(15)

    def kill(self: inout[Self]) -> None:
        self.send_signal(9)


def end_of[T: (str, bytes)](like: T, file: int, how: str, options: Options) -> IO[T] | None:
    if file < 0:
        return None
    return opened(like, file, how if isinstance(like, str) else f"{how}b", options.buffering, options.coding)


def open_end(end: TextIO | BinaryIO | None) -> int:
    return -1 if end is None or end.closed else end.fileno()


def given_out(stdin: Stream, stdout: Stream, stderr: Stream, has_input: bool, captures: bool) -> Options:
    if has_input and stdin is not None:
        raise ValueError("stdin and input arguments may not both be used.")
    if captures and (stdout is not None or stderr is not None):
        raise ValueError("stdout and stderr arguments may not be used with capture_output.")
    source = PIPE if has_input else number_of(stdin)
    return Options(source, PIPE if captures else number_of(stdout), PIPE if captures else number_of(stderr))


def finished[T: (str, bytes)](
    args: Words, options: Options, like: own[T], input: T | None, timeout: float | None, check: bool
) -> CompletedProcess[T]:
    child = Popen(args, options, like)
    try:
        out, err = child.communicate(input, timeout)
    except BaseException:
        child.kill()
        child.wait()
        raise
    code = child.returncode or 0
    has_out, has_err = child.stdout is not None, child.stderr is not None
    if check and code != 0:
        raise CalledProcessError(code, child.args, out if has_out else None, err if has_err else None)
    return CompletedProcess(child.args, code, out if has_out else None, err if has_err else None)


def Popen__made(
    args: Words,
    bufsize: int = -1,
    *,
    stdin: Stream = None,
    stdout: Stream = None,
    stderr: Stream = None,
    executable: AnyPath | None = None,
    close_fds: bool = True,
    shell: bool = False,
    cwd: AnyPath | None = None,
    env: Settings = None,
    universal_newlines: Literal[False] | None = False,
    text: Literal[False] | None = False,
    encoding: None = None,
    errors: None = None,
    start_new_session: bool = False,
    process_group: int | None = None,
) -> Popen[bytes]:
    options = Options(stdin, stdout, stderr)
    options.within(shell, cwd, env)
    options.more(executable, bufsize, start_new_session, process_group)
    return Popen(args, options, b"")


def Popen__text(
    args: Words,
    bufsize: int = -1,
    *,
    stdin: Stream = None,
    stdout: Stream = None,
    stderr: Stream = None,
    executable: AnyPath | None = None,
    close_fds: bool = True,
    shell: bool = False,
    cwd: AnyPath | None = None,
    env: Settings = None,
    universal_newlines: Literal[True] | None = True,
    text: Literal[True] | None = True,
    encoding: str | None = None,
    errors: str | None = None,
    start_new_session: bool = False,
    process_group: int | None = None,
) -> Popen[str]:
    options = Options(stdin, stdout, stderr)
    options.within(shell, cwd, env)
    options.more(executable, bufsize, start_new_session, process_group)
    options.coding = (encoding or "utf-8", errors or "strict")
    return Popen(args, options, "")


Popen__universal_newlines = Popen__text
Popen__encoding = Popen__text
Popen__errors = Popen__text


def run(
    args: Words,
    *,
    input: bytes | None = None,
    capture_output: bool = False,
    timeout: float | None = None,
    check: bool = False,
    stdin: Stream = None,
    stdout: Stream = None,
    stderr: Stream = None,
    executable: AnyPath | None = None,
    close_fds: bool = True,
    shell: bool = False,
    cwd: AnyPath | None = None,
    env: Settings = None,
    universal_newlines: Literal[False] | None = False,
    text: Literal[False] | None = False,
    encoding: None = None,
    errors: None = None,
    start_new_session: bool = False,
    process_group: int | None = None,
) -> CompletedProcess[bytes]:
    options = given_out(stdin, stdout, stderr, input is not None, capture_output)
    options.within(shell, cwd, env)
    options.more(executable, -1, start_new_session, process_group)
    return finished(args, options, b"", input, timeout, check)


def run__text(
    args: Words,
    *,
    input: str | None = None,
    capture_output: bool = False,
    timeout: float | None = None,
    check: bool = False,
    stdin: Stream = None,
    stdout: Stream = None,
    stderr: Stream = None,
    executable: AnyPath | None = None,
    close_fds: bool = True,
    shell: bool = False,
    cwd: AnyPath | None = None,
    env: Settings = None,
    universal_newlines: Literal[True] | None = True,
    text: Literal[True] | None = True,
    encoding: str | None = None,
    errors: str | None = None,
    start_new_session: bool = False,
    process_group: int | None = None,
) -> CompletedProcess[str]:
    options = given_out(stdin, stdout, stderr, input is not None, capture_output)
    options.within(shell, cwd, env)
    options.more(executable, -1, start_new_session, process_group)
    options.coding = (encoding or "utf-8", errors or "strict")
    return finished(args, options, "", input, timeout, check)


run__universal_newlines = run__text
run__encoding = run__text
run__errors = run__text


def check_output(
    args: Words,
    *,
    input: bytes | None = None,
    timeout: float | None = None,
    stdin: Stream = None,
    stderr: Stream = None,
    executable: AnyPath | None = None,
    close_fds: bool = True,
    shell: bool = False,
    cwd: AnyPath | None = None,
    env: Settings = None,
    universal_newlines: Literal[False] | None = False,
    text: Literal[False] | None = False,
    encoding: None = None,
    errors: None = None,
    start_new_session: bool = False,
    process_group: int | None = None,
) -> bytes:
    options = given_out(stdin, PIPE, stderr, input is not None, False)
    options.within(shell, cwd, env)
    options.more(executable, -1, start_new_session, process_group)
    return finished(args, options, b"", input, timeout, True).stdout


def check_output__text(
    args: Words,
    *,
    input: str | None = None,
    timeout: float | None = None,
    stdin: Stream = None,
    stderr: Stream = None,
    executable: AnyPath | None = None,
    close_fds: bool = True,
    shell: bool = False,
    cwd: AnyPath | None = None,
    env: Settings = None,
    universal_newlines: Literal[True] | None = True,
    text: Literal[True] | None = True,
    encoding: str | None = None,
    errors: str | None = None,
    start_new_session: bool = False,
    process_group: int | None = None,
) -> str:
    options = given_out(stdin, PIPE, stderr, input is not None, False)
    options.within(shell, cwd, env)
    options.more(executable, -1, start_new_session, process_group)
    options.coding = (encoding or "utf-8", errors or "strict")
    return finished(args, options, "", input, timeout, True).stdout


check_output__universal_newlines = check_output__text
check_output__encoding = check_output__text
check_output__errors = check_output__text


def call(
    args: Words,
    *,
    timeout: float | None = None,
    stdin: Stream = None,
    stdout: Stream = None,
    stderr: Stream = None,
    executable: AnyPath | None = None,
    close_fds: bool = True,
    shell: bool = False,
    cwd: AnyPath | None = None,
    env: Settings = None,
    start_new_session: bool = False,
    process_group: int | None = None,
) -> int:
    options = Options(stdin, stdout, stderr)
    options.within(shell, cwd, env)
    options.more(executable, -1, start_new_session, process_group)
    return finished(args, options, b"", None, timeout, False).returncode


def check_call(
    args: Words,
    *,
    timeout: float | None = None,
    stdin: Stream = None,
    stdout: Stream = None,
    stderr: Stream = None,
    executable: AnyPath | None = None,
    close_fds: bool = True,
    shell: bool = False,
    cwd: AnyPath | None = None,
    env: Settings = None,
    start_new_session: bool = False,
    process_group: int | None = None,
) -> int:
    options = Options(stdin, stdout, stderr)
    options.within(shell, cwd, env)
    options.more(executable, -1, start_new_session, process_group)
    return finished(args, options, b"", None, timeout, True).returncode


def getstatusoutput(cmd: str, *, encoding: str | None = None, errors: str | None = None) -> tuple[int, str]:
    done = run__text(cmd, shell=True, stdout=PIPE, stderr=STDOUT, encoding=encoding, errors=errors)
    return done.returncode, done.stdout.removesuffix("\n")


def getoutput(cmd: str, *, encoding: str | None = None, errors: str | None = None) -> str:
    return getstatusoutput(cmd, encoding=encoding, errors=errors)[1]
