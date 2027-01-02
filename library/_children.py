from typing import Self

from typethon import Raw, inout

from _environ import Environ
from os import waitstatus_to_exitcode
from os.path import isdir

__all__ = [
    "CHUNK",
    "Coding",
    "DEVNULL",
    "INHERITED",
    "Kept",
    "Options",
    "PIPE",
    "STDOUT",
    "Settings",
    "Stream",
    "Words",
    "kept",
    "number_of",
    "process_signal",
    "started",
    "status_of",
    "without_null",
    "words_of",
]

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


def kept(args: Kept) -> Kept:
    if isinstance(args, str):
        return args
    return args.copy() if isinstance(args, list) else args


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
