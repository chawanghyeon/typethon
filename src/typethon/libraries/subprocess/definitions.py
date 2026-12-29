from __future__ import annotations

import math
import time
from typing import Final, Generic, Self, TypeVar

from typethon import inout, own
from typethon.libraries.io.definitions import BinaryIO, BinaryIO__opened, TextIO, TextIO__opened

T = TypeVar("T")
TOO_LATE: Final = ""
PIPE = -1
STDOUT = -2
DEVNULL = -3
SIGNALS: Final = ""


def signal_name(number: int) -> str:
    for row in SIGNALS.split("\n"):
        code, _, name = row.partition(" ")
        if code == str(number):
            return name
    return ""


def shown_command(cmd: list[str], shown: str) -> str:
    return shown if shown != "" else str(cmd)


def repr_command(cmd: list[str], shown: str, text: bool) -> str:
    return repr(shown) if text else shown_command(cmd, shown)


def failure_text(returncode: int, text: str) -> str:
    if returncode < 0:
        name = signal_name(-returncode)
        if name != "":
            return f"Command '{text}' died with <Signals.{name}: {-returncode}>."
        return f"Command '{text}' died with unknown signal {-returncode}."
    return f"Command '{text}' returned non-zero exit status {returncode}."


class SubprocessError(Exception):
    pass


class CalledProcessError(SubprocessError):
    def __init__(
        self,
        returncode: int,
        cmd: own[list[str]],
        output: str = "",
        stderr: str = "",
        *,
        ttw__shown: str = "",
        ttw__outputs: str = "",
    ) -> None:
        super().__init__(failure_text(returncode, shown_command(cmd, ttw__shown)))
        self.ttw__args_form = f"({returncode}, {repr_command(cmd, ttw__shown, ttw__shown != '')}{ttw__outputs})"
        self.returncode: int = returncode
        self.cmd: list[str] = cmd
        self.output: str = output
        self.stdout: str = output
        self.stderr: str = stderr


class TimeoutExpired(SubprocessError):
    def __init__(
        self, cmd: own[list[str]], timeout: float, output: str = "", stderr: str = "", *, ttw__shown: str = ""
    ) -> None:
        super().__init__(f"Command '{shown_command(cmd, ttw__shown)}' timed out after {timeout} seconds")
        self.ttw__args_form = f"({repr_command(cmd, ttw__shown, ttw__shown != '')}, {timeout})"
        self.cmd: list[str] = cmd
        self.timeout: float = timeout
        self.output: str = output
        self.stdout: str = output
        self.stderr: str = stderr


class CompletedProcess(Generic[T]):
    def __init__(
        self,
        args: own[list[str]],
        returncode: int,
        stdout: own[T],
        stderr: own[T],
        *,
        ttw__shown: str = "",
        ttw__single: bool = False,
        ttw__held: int = 3,
    ) -> None:
        self.args: list[str] = args
        self.returncode: int = returncode
        self.stdout: T = stdout
        self.stderr: T = stderr
        self.ttw__shown: str = ttw__shown
        self.ttw__single: bool = ttw__single
        self.ttw__held: int = ttw__held

    def ttw__text(self, data: str) -> str:
        return data

    def ttw__text_bytes(self, data: bytes) -> str:
        return decoded(data)

    def check_returncode(self) -> None:
        if self.returncode != 0:
            out, err = self.ttw__text(self.stdout), self.ttw__text(self.stderr)
            outputs = f", {self.stdout!r}" if self.ttw__held & 1 else ", None"
            outputs += f", {self.stderr!r}" if self.ttw__held & 2 else ", None"
            raise CalledProcessError(
                self.returncode, self.args.copy(), out, err, ttw__shown=self.ttw__shown, ttw__outputs=outputs
            )

    def __repr__(self) -> str:
        shown = repr_command(self.args, self.ttw__shown, self.ttw__single)
        parts = [f"args={shown}", f"returncode={self.returncode!r}"]
        if self.ttw__held & 1:
            parts.append(f"stdout={self.stdout!r}")
        if self.ttw__held & 2:
            parts.append(f"stderr={self.stderr!r}")
        return "CompletedProcess(" + ", ".join(parts) + ")"


class Raw:
    def __init__(self, argv: own[list[str]], shown: str, code: int, out: bytes, err: bytes, held: int) -> None:
        self.argv: list[str] = argv
        self.shown: str = shown
        self.code: int = code
        self.out: bytes = out
        self.err: bytes = err
        self.held: int = held


def words_of(args: str | list[str] | tuple[str, ...]) -> list[str]:
    if isinstance(args, str):
        return [args]
    if isinstance(args, tuple):
        return list(args)
    return args.copy()


def command(args: str | list[str] | tuple[str, ...], shell: bool) -> list[str]:
    words = words_of(args)
    if len(words) == 0:
        raise IndexError("list index out of range")
    return ["/bin/sh", "-c", *words] if shell else words


def spelled(args: str | list[str] | tuple[str, ...], shell: bool) -> str:
    if isinstance(args, str):
        return args
    if isinstance(args, tuple):
        return str(args)
    return str(args) if shell else ""


def mode_of(fd: int | None) -> int:
    if fd is None:
        return 0
    if fd == PIPE:
        return 1
    if fd == DEVNULL:
        return 2
    return 3 if fd == STDOUT else 0


def decoded(data: bytes) -> str:
    return data.decode("utf-8", "replace")


def read_as(data: bytes, errors: str) -> str:
    if errors == "replace":
        return decoded(data)
    return data.decode("utf-8", "ignore") if errors == "ignore" else data.decode("utf-8")


def as_text(data: bytes, errors: str = "strict") -> str:
    return read_as(data, errors).replace("\r\n", "\n").replace("\r", "\n")


def told(data: bytes, errors: str) -> str:
    return decoded(data) if errors == "" else as_text(data, errors)


def texts_of(raw: Raw, errors: str) -> tuple[str, str]:
    return ("", "") if raw.code == 0 else (told(raw.out, errors), told(raw.err, errors))


def flags_of(out_mode: int, err_mode: int, stdin: int | None, has_input: bool, has_env: bool, has_cwd: bool) -> int:
    flags = (out_mode << 3) | (err_mode << 5)
    if has_input or stdin == PIPE:
        flags |= 4
    if stdin == DEVNULL:
        flags |= 128
    if has_env:
        flags |= 1
    if has_cwd:
        flags |= 2
    return flags


def settings(env: dict[str, str] | None) -> list[str]:
    pairs: list[str] = []
    if env is None:
        return pairs
    for key, value in env.items():
        if "=" in key:
            raise ValueError("illegal environment variable name")
        pairs.append(key + "=" + value)
    return pairs


def packed(items: list[str]) -> str:
    for item in items:
        if "\x00" in item:
            raise ValueError("embedded null byte")
    return "\x00".join(items)


def expects_millis(seconds: float) -> None:
    if math.isnan(seconds):
        raise ValueError("cannot convert float NaN to integer")
    if math.isinf(seconds) and seconds > 0.0:
        raise OverflowError("cannot convert float infinity to integer")
    if seconds >= 9223372036.854775807:
        raise OverflowError(TOO_LATE)
    if seconds > 2147483.647:
        raise OverflowError("timeout is too large")


def execute(
    args: str | list[str] | tuple[str, ...],
    stdin: int | None,
    input_data: bytes | None,
    stdout: int | None,
    stderr: int | None,
    capture_output: bool,
    shell: bool,
    cwd: str | None,
    timeout: float | None,
    check: bool,
    env: dict[str, str] | None,
    errors: str = "",
) -> Raw:
    out_mode = mode_of(stdout)
    err_mode = mode_of(stderr)
    if capture_output:
        if stdout is not None or stderr is not None:
            raise ValueError("stdout and stderr arguments may not be used with capture_output.")
        out_mode = 1
        err_mode = 1
    if input_data is not None and stdin is not None:
        raise ValueError("stdin and input arguments may not both be used.")
    argv = command(args, shell)
    pairs = settings(env)
    flags = flags_of(out_mode, err_mode, stdin, input_data is not None, env is not None, cwd is not None)
    fed = input_data is not None and len(input_data) > 0
    if timeout is not None and (fed or 1 in (out_mode, err_mode)):
        expects_millis(timeout)
    limit = -1.0 if timeout is None else max(timeout, 0.0)
    code = ttw__native_fs_proc_run(
        packed(argv),
        packed(pairs),
        "" if cwd is None else cwd,
        b"" if input_data is None else input_data,
        flags,
        limit,
        given(stdin),
        given(stdout),
        given(stderr),
    )
    held = (1 if out_mode == 1 else 0) | (2 if err_mode == 1 else 0)
    raw = Raw(argv, spelled(args, shell), code, ttw__native_fs_proc_out(), ttw__native_fs_proc_err(), held)
    if timeout is not None and ttw__native_fs_proc_state() == 1:
        raise TimeoutExpired(raw.argv.copy(), timeout, decoded(raw.out), decoded(raw.err), ttw__shown=raw.shown)
    if check and code != 0:
        out, err = texts_of(raw, errors)
        raise CalledProcessError(code, raw.argv.copy(), out, err, ttw__shown=raw.shown)
    return raw


def descriptor(stream: int | None) -> int | None:
    return stream


def descriptor__text(stream: TextIO | None) -> int | None:
    return None if stream is None else stream.fileno()


def descriptor__bytes(stream: BinaryIO | None) -> int | None:
    return None if stream is None else stream.fileno()


def given(stream: int | None) -> int:
    return -1 if stream is None or stream < 0 else stream


class Started:
    def __init__(self, argv: own[list[str]], shown: str, text: bool, pid: int) -> None:
        self.argv: list[str] = argv
        self.shown: str = shown
        self.text: bool = text
        self.pid: int = pid


def launched(
    args: str | list[str] | tuple[str, ...],
    stdin: int | None,
    stdout: int | None,
    stderr: int | None,
    shell: bool,
    cwd: str | None,
    env: dict[str, str] | None,
    start_new_session: bool,
) -> Started:
    argv = command(args, shell)
    flags = flags_of(mode_of(stdout), mode_of(stderr), stdin, False, env is not None, cwd is not None)
    pairs = settings(env)
    session = 256 if start_new_session else 0
    pid = ttw__native_fs_proc_start(
        packed(argv),
        packed(pairs),
        "" if cwd is None else cwd,
        flags + session,
        given(stdin),
        given(stdout),
        given(stderr),
    )
    return Started(argv, spelled(args, shell), isinstance(args, str), pid)


class Stream(Protocol):
    @property
    def closed(self) -> bool: ...

    def close(self: inout[Self]) -> None: ...

    def flush(self: inout[Self]) -> None: ...

    def fileno(self) -> int: ...


S = TypeVar("S", bound=Stream)


class Child(Generic[S]):
    def __init__(
        self, started: own[Started], stdin: own[S | None], stdout: own[S | None], stderr: own[S | None]
    ) -> None:
        self.pid: int = started.pid
        self.ttw__argv: list[str] = started.argv
        self.ttw__shown: str = started.shown
        self.ttw__text: bool = started.text
        self.stdin: S | None = stdin
        self.stdout: S | None = stdout
        self.stderr: S | None = stderr
        self.returncode: int | None = None
        self.ttw__talking: bool = False
        self.ttw__unsent: bytes = b""
        self.ttw__read_out: bytes = b""
        self.ttw__read_err: bytes = b""

    def __del__(self) -> None:
        if self.returncode is None:
            ttw__native_fs_proc_leave(self.pid)

    @property
    def args(self) -> str | list[str]:
        if self.ttw__text:
            return self.ttw__shown
        return self.ttw__argv.copy()

    def __repr__(self) -> str:
        shown = repr_command(self.ttw__argv, self.ttw__shown, self.ttw__text)
        text = f"<Popen: returncode: {self.returncode} args: {shown}>"
        return text if len(text) <= 80 else text[:76] + "...>"

    def ttw__reaped(self: inout[Self], limit: float) -> bool:
        if self.returncode is None:
            code = ttw__native_fs_proc_reap(self.pid, limit)
            if ttw__native_fs_proc_state() == 1:
                return False
            self.returncode = code
        return True

    def poll(self: inout[Self]) -> int | None:
        self.ttw__reaped(0.0)
        return self.returncode

    def wait(self: inout[Self], timeout: float | None = None) -> int:
        if not self.ttw__reaped(-1.0 if timeout is None else max(timeout, 0.0)) and timeout is not None:
            raise TimeoutExpired(self.ttw__argv.copy(), timeout, "", "", ttw__shown=self.ttw__shown)
        code = self.returncode
        return 0 if code is None else code

    def send_signal(self: inout[Self], sig: int) -> None:
        if self.poll() is None:
            ttw__native_fs_proc_signal(self.pid, sig)

    def terminate(self: inout[Self]) -> None:
        self.send_signal(15)

    def kill(self: inout[Self]) -> None:
        self.send_signal(9)

    def __enter__(self) -> Self:
        return self

    def __exit__(self: inout[Self], exc_type: object, exc: object, tb: object) -> None:
        self.ttw__finish()

    def ttw__finish(self: inout[Self]) -> None:
        try:
            self.ttw__shut()
        finally:
            self.wait()

    def ttw__shut(self: inout[Self]) -> None:
        if self.stdout is not None:
            self.stdout.close()
        if self.stderr is not None:
            self.stderr.close()
        if self.stdin is not None:
            self.stdin.close()

    def ttw__flush(self: inout[Self]) -> None:
        if self.stdin is not None and not self.stdin.closed:
            try:
                self.stdin.flush()
            except BrokenPipeError:
                pass

    def ttw__fed(self: inout[Self]) -> None:
        if self.stdin is not None and len(self.ttw__unsent) == 0:
            try:
                self.stdin.close()
            except BrokenPipeError:
                pass

    def ttw__feeds(self) -> bool:
        return self.stdin is not None and not self.stdin.closed

    def ttw__only_read(self, timeout: float | None) -> int:
        if timeout is not None or self.ttw__talking or self.stdin is not None:
            return 0
        if self.stderr is None:
            return 1
        return 2 if self.stdout is None else 0

    def ttw__talk(self: inout[Self], data: bytes | None, timeout: float | None) -> None:
        if self.ttw__talking and data is not None and len(data) > 0:
            raise ValueError("Cannot send input after starting communication")
        if not self.ttw__talking:
            self.ttw__unsent = b"" if data is None else data
            self.ttw__flush()
            self.ttw__fed()
        self.ttw__talking = True
        self.ttw__exchange(timeout)
        self.ttw__shut()

    def ttw__late(self: inout[Self], limit: float) -> bool:
        sent = ttw__native_fs_proc_talk(
            -1 if self.stdin is None or self.stdin.closed else self.stdin.fileno(),
            -1 if self.stdout is None or self.stdout.closed else self.stdout.fileno(),
            -1 if self.stderr is None or self.stderr.closed else self.stderr.fileno(),
            self.ttw__unsent,
            limit,
        )
        late = ttw__native_fs_proc_state() == 1
        self.ttw__read_out += ttw__native_fs_proc_out()
        self.ttw__read_err += ttw__native_fs_proc_err()
        self.ttw__unsent = self.ttw__unsent[sent:]
        self.ttw__fed()
        return late

    def ttw__exchange(self: inout[Self], timeout: float | None) -> None:
        if timeout is not None:
            expects_millis(timeout)
        start = time.monotonic()
        feeds = self.ttw__feeds()
        late = self.ttw__late(-1.0 if timeout is None else max(timeout, 0.0))
        if feeds and not late:
            late = self.ttw__late(-1.0 if timeout is None else max(timeout - (time.monotonic() - start), 0.0))
        if timeout is None:
            self.wait()
        elif late or not self.ttw__reaped(max(timeout - (time.monotonic() - start), 0.0)):
            raise TimeoutExpired(
                self.ttw__argv.copy(),
                timeout,
                decoded(self.ttw__read_out),
                decoded(self.ttw__read_err),
                ttw__shown=self.ttw__shown,
            )


def text_reader(which: int) -> TextIO | None:
    fd = ttw__native_fs_proc_end(which)
    return None if fd < 0 else TextIO__opened(open(fd, encoding="utf-8"))


def text_writer() -> TextIO | None:
    fd = ttw__native_fs_proc_end(0)
    return None if fd < 0 else TextIO__opened(open(fd, "w", encoding="utf-8"))


def byte_reader(which: int) -> BinaryIO | None:
    fd = ttw__native_fs_proc_end(which)
    return None if fd < 0 else BinaryIO__opened(open(fd, "rb"))


def byte_writer() -> BinaryIO | None:
    fd = ttw__native_fs_proc_end(0)
    return None if fd < 0 else BinaryIO__opened(open(fd, "wb"))


class Popen(Child[BinaryIO]):
    def __init__(
        self,
        args: str | list[str] | tuple[str, ...],
        bufsize: int = -1,
        *,
        stdin: int | None = None,
        stdout: int | None = None,
        stderr: int | None = None,
        close_fds: bool = True,
        shell: bool = False,
        cwd: str | None = None,
        env: dict[str, str] | None = None,
        start_new_session: bool = False,
    ) -> None:
        started = launched(args, stdin, stdout, stderr, shell, cwd, env, start_new_session)
        try:
            writer, reader, errors = byte_writer(), byte_reader(1), byte_reader(2)
        except OSError:
            ttw__native_fs_proc_undo(started.pid)
            raise
        super().__init__(started, writer, reader, errors)

    def communicate(self: inout[Self], input: bytes | None = None, timeout: float | None = None) -> tuple[bytes, bytes]:
        only = self.ttw__only_read(timeout)
        if only == 1 and self.stdout is not None:
            whole = self.stdout.read()
            self.ttw__finish()
            return whole, b""
        if only == 2 and self.stderr is not None:
            whole = self.stderr.read()
            self.ttw__finish()
            return b"", whole
        self.ttw__talk(input, timeout)
        return self.ttw__read_out, self.ttw__read_err


class PopenText(Child[TextIO]):
    def __init__(
        self,
        args: str | list[str] | tuple[str, ...],
        bufsize: int = -1,
        *,
        stdin: int | None = None,
        stdout: int | None = None,
        stderr: int | None = None,
        close_fds: bool = True,
        shell: bool = False,
        cwd: str | None = None,
        env: dict[str, str] | None = None,
        universal_newlines: bool = True,
        start_new_session: bool = False,
        text: bool = True,
    ) -> None:
        started = launched(args, stdin, stdout, stderr, shell, cwd, env, start_new_session)
        try:
            writer, reader, errors = text_writer(), text_reader(1), text_reader(2)
        except OSError:
            ttw__native_fs_proc_undo(started.pid)
            raise
        super().__init__(started, writer, reader, errors)

    def communicate(self: inout[Self], input: str | None = None, timeout: float | None = None) -> tuple[str, str]:
        only = self.ttw__only_read(timeout)
        if only == 1 and self.stdout is not None:
            whole = self.stdout.read()
            self.ttw__finish()
            return whole, ""
        if only == 2 and self.stderr is not None:
            whole = self.stderr.read()
            self.ttw__finish()
            return "", whole
        self.ttw__talk(None if input is None else input.encode("utf-8"), timeout)
        return as_text(self.ttw__read_out), as_text(self.ttw__read_err)


def run(
    args: str | list[str] | tuple[str, ...],
    *,
    stdin: int | None = None,
    input: bytes | None = None,
    stdout: int | None = None,
    stderr: int | None = None,
    capture_output: bool = False,
    shell: bool = False,
    cwd: str | None = None,
    timeout: float | None = None,
    check: bool = False,
    env: dict[str, str] | None = None,
) -> CompletedProcess[bytes]:
    raw = execute(args, stdin, input, stdout, stderr, capture_output, shell, cwd, timeout, check, env)
    single = isinstance(args, str)
    return CompletedProcess(
        raw.argv, raw.code, raw.out, raw.err, ttw__shown=raw.shown, ttw__single=single, ttw__held=raw.held
    )


def run_text(
    args: str | list[str] | tuple[str, ...],
    *,
    stdin: int | None = None,
    input: str | None = None,
    stdout: int | None = None,
    stderr: int | None = None,
    capture_output: bool = False,
    shell: bool = False,
    cwd: str | None = None,
    timeout: float | None = None,
    check: bool = False,
    env: dict[str, str] | None = None,
    text: bool = True,
    universal_newlines: bool = True,
    errors: str = "strict",
) -> CompletedProcess[str]:
    data = None if input is None else input.encode("utf-8")
    raw = execute(args, stdin, data, stdout, stderr, capture_output, shell, cwd, timeout, check, env, errors)
    out, err = as_text(raw.out, errors), as_text(raw.err, errors)
    single = isinstance(args, str)
    return CompletedProcess(raw.argv, raw.code, out, err, ttw__shown=raw.shown, ttw__single=single, ttw__held=raw.held)


def check_output(
    args: str | list[str] | tuple[str, ...],
    *,
    stdin: int | None = None,
    input: bytes | None = None,
    stderr: int | None = None,
    shell: bool = False,
    cwd: str | None = None,
    timeout: float | None = None,
    env: dict[str, str] | None = None,
) -> bytes:
    return execute(args, stdin, input, PIPE, stderr, False, shell, cwd, timeout, True, env).out


def check_output_text(
    args: str | list[str] | tuple[str, ...],
    *,
    stdin: int | None = None,
    input: str | None = None,
    stderr: int | None = None,
    shell: bool = False,
    cwd: str | None = None,
    timeout: float | None = None,
    env: dict[str, str] | None = None,
    text: bool = True,
    universal_newlines: bool = True,
    errors: str = "strict",
) -> str:
    data = None if input is None else input.encode("utf-8")
    raw = execute(args, stdin, data, PIPE, stderr, False, shell, cwd, timeout, True, env, errors)
    return as_text(raw.out, errors)


def call(
    args: str | list[str] | tuple[str, ...],
    *,
    stdin: int | None = None,
    stdout: int | None = None,
    stderr: int | None = None,
    shell: bool = False,
    cwd: str | None = None,
    timeout: float | None = None,
    env: dict[str, str] | None = None,
) -> int:
    return execute(args, stdin, None, stdout, stderr, False, shell, cwd, timeout, False, env).code


def check_call(
    args: str | list[str] | tuple[str, ...],
    *,
    stdin: int | None = None,
    stdout: int | None = None,
    stderr: int | None = None,
    shell: bool = False,
    cwd: str | None = None,
    timeout: float | None = None,
    env: dict[str, str] | None = None,
) -> int:
    return execute(args, stdin, None, stdout, stderr, False, shell, cwd, timeout, True, env).code


def getstatusoutput(cmd: str) -> tuple[int, str]:
    raw = execute(cmd, None, None, PIPE, STDOUT, False, True, None, None, False, None)
    text = as_text(raw.out)
    return (raw.code, text.removesuffix("\n"))


def getoutput(cmd: str) -> str:
    return getstatusoutput(cmd)[1]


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
