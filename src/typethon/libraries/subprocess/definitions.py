from __future__ import annotations

from typing import Generic, TypeVar

from typethon import own

T = TypeVar("T")
PIPE = -1
STDOUT = -2
DEVNULL = -3
SIGNALS = {
    1: "SIGHUP",
    2: "SIGINT",
    3: "SIGQUIT",
    4: "SIGILL",
    5: "SIGTRAP",
    6: "SIGABRT",
    8: "SIGFPE",
    9: "SIGKILL",
    11: "SIGSEGV",
    13: "SIGPIPE",
    14: "SIGALRM",
    15: "SIGTERM",
}


def shown_command(cmd: list[str], shown: str) -> str:
    return shown if shown != "" else str(cmd)


def failure_text(returncode: int, text: str) -> str:
    if returncode < 0:
        name = SIGNALS.get(-returncode, "")
        if name != "":
            return f"Command '{text}' died with <Signals.{name}: {-returncode}>."
        return f"Command '{text}' died with unknown signal {-returncode}."
    return f"Command '{text}' returned non-zero exit status {returncode}."


class SubprocessError(Exception):
    pass


class CalledProcessError(SubprocessError):
    def __init__(
        self, returncode: int, cmd: own[list[str]], output: str = "", stderr: str = "", shown: str = ""
    ) -> None:
        super().__init__(failure_text(returncode, shown_command(cmd, shown)))
        self.returncode: int = returncode
        self.cmd: list[str] = cmd
        self.output: str = output
        self.stdout: str = output
        self.stderr: str = stderr


class TimeoutExpired(SubprocessError):
    def __init__(
        self, cmd: own[list[str]], timeout: float, output: str = "", stderr: str = "", shown: str = ""
    ) -> None:
        super().__init__(f"Command '{shown_command(cmd, shown)}' timed out after {timeout} seconds")
        self.cmd: list[str] = cmd
        self.timeout: float = timeout
        self.output: str = output
        self.stdout: str = output
        self.stderr: str = stderr


class CompletedProcess(Generic[T]):
    def __init__(self, args: own[list[str]], returncode: int, stdout: own[T], stderr: own[T]) -> None:
        self.args: list[str] = args
        self.returncode: int = returncode
        self.stdout: T = stdout
        self.stderr: T = stderr

    def check_returncode(self) -> None:
        if self.returncode != 0:
            raise CalledProcessError(self.returncode, self.args.copy())

    def __repr__(self) -> str:
        parts = [f"args={self.args!r}", f"returncode={self.returncode!r}"]
        if len(self.stdout) > 0:
            parts.append(f"stdout={self.stdout!r}")
        if len(self.stderr) > 0:
            parts.append(f"stderr={self.stderr!r}")
        return "CompletedProcess(" + ", ".join(parts) + ")"


class Raw:
    def __init__(self, argv: own[list[str]], code: int, out: bytes, err: bytes) -> None:
        self.argv: list[str] = argv
        self.code: int = code
        self.out: bytes = out
        self.err: bytes = err


def command(args: str | list[str], shell: bool) -> list[str]:
    if isinstance(args, str):
        return ["/bin/sh", "-c", args] if shell else [args]
    if len(args) == 0:
        raise IndexError("list index out of range")
    return ["/bin/sh", "-c", *args] if shell else args.copy()


def mode_of(fd: int | None) -> int:
    if fd is None:
        return 0
    if fd == PIPE:
        return 1
    if fd == DEVNULL:
        return 2
    if fd == STDOUT:
        return 3
    raise ValueError("a stream is PIPE, DEVNULL, STDOUT or None")


def decoded(data: bytes) -> str:
    return data.decode("utf-8", "replace")


def as_text(data: bytes) -> str:
    return data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")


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


def execute(
    args: str | list[str],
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
    limit = -1.0 if timeout is None else max(timeout, 0.0)
    code = ttw__native_fs_proc_run(
        packed(argv),
        packed(pairs),
        "" if cwd is None else cwd,
        b"" if input_data is None else input_data,
        flags,
        limit,
    )
    raw = Raw(argv, code, ttw__native_fs_proc_out(), ttw__native_fs_proc_err())
    shown = args if isinstance(args, str) else ""
    if ttw__native_fs_proc_state() == 1:
        raise TimeoutExpired(raw.argv.copy(), limit, decoded(raw.out), decoded(raw.err), shown)
    if check and code != 0:
        raise CalledProcessError(code, raw.argv.copy(), decoded(raw.out), decoded(raw.err), shown)
    return raw


def run(
    args: str | list[str],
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
    return CompletedProcess(raw.argv, raw.code, raw.out, raw.err)


def run_text(
    args: str | list[str],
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
) -> CompletedProcess[str]:
    data = None if input is None else input.encode("utf-8")
    raw = execute(args, stdin, data, stdout, stderr, capture_output, shell, cwd, timeout, check, env)
    return CompletedProcess(raw.argv, raw.code, as_text(raw.out), as_text(raw.err))


def check_output(
    args: str | list[str],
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
    args: str | list[str],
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
) -> str:
    data = None if input is None else input.encode("utf-8")
    return as_text(execute(args, stdin, data, PIPE, stderr, False, shell, cwd, timeout, True, env).out)


def call(
    args: str | list[str],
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
    args: str | list[str],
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
    "SubprocessError",
    "TimeoutExpired",
    "call",
    "check_call",
    "check_output",
    "getoutput",
    "getstatusoutput",
    "run",
]
