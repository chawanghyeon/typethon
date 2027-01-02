import os.path as path
import sys
from collections.abc import Callable, Sequence
from typing import NamedTuple, NoReturn, Self

from _environ import environ
from _system import FILE, FOLDER, LINK, checked, done, done_to, fdopen, here, is_kind, list_folder, small, stat_parts, target
from typethon import Raw, borrow, inout, own

__all__ = [
    "DirEntry",
    "EX_CONFIG",
    "EX_DATAERR",
    "EX_IOERR",
    "EX_NOINPUT",
    "EX_NOPERM",
    "EX_OK",
    "EX_OSERR",
    "EX_SOFTWARE",
    "EX_TEMPFAIL",
    "EX_UNAVAILABLE",
    "EX_USAGE",
    "F_OK",
    "O_APPEND",
    "O_CREAT",
    "O_EXCL",
    "O_NONBLOCK",
    "O_RDONLY",
    "O_RDWR",
    "O_SYNC",
    "O_TRUNC",
    "O_WRONLY",
    "R_OK",
    "SEEK_CUR",
    "SEEK_END",
    "SEEK_SET",
    "W_OK",
    "X_OK",
    "_exit",
    "abort",
    "access",
    "chdir",
    "chmod",
    "chown",
    "close",
    "cpu_count",
    "curdir",
    "devnull",
    "dup",
    "dup2",
    "environ",
    "execv",
    "execve",
    "execvp",
    "execvpe",
    "extsep",
    "fchmod",
    "fdopen",
    "fspath",
    "fsync",
    "get_terminal_size",
    "getcwd",
    "getegid",
    "getenv",
    "geteuid",
    "getgid",
    "getlogin",
    "getpgid",
    "getpgrp",
    "getpid",
    "getppid",
    "getsid",
    "getuid",
    "isatty",
    "kill",
    "killpg",
    "linesep",
    "link",
    "listdir",
    "lstat",
    "makedirs",
    "mkdir",
    "name",
    "nice",
    "open",
    "pardir",
    "path",
    "pathsep",
    "pipe",
    "read",
    "readlink",
    "remove",
    "removedirs",
    "rename",
    "replace",
    "rmdir",
    "scandir",
    "sep",
    "setsid",
    "stat",
    "stat_result",
    "strerror",
    "symlink",
    "system",
    "terminal_size",
    "truncate",
    "umask",
    "unlink",
    "urandom",
    "utime",
    "waitstatus_to_exitcode",
    "walk",
    "write",
]
__lacks__ = {
    "error": "write `OSError`, which is the same class",
    "fork": "write `subprocess.run` to start a program, or `asyncio.create_task` to do two things at a time",
    "getcwdb": "write `os.getcwd().encode()`",
    "popen": "write `subprocess.run(command, shell=True, capture_output=True, text=True)`",
    "putenv": "write `os.environ[key] = value`",
    "spawnv": "write `subprocess.run([...])`",
    "startfile": "write `subprocess.run([...])`",
    "unsetenv": "write `del os.environ[key]`",
}
__facts__ = {"name": '"posix"'}

name = "posix"
curdir = "."
pardir = ".."
extsep = "."
sep = "/"
pathsep = ":"
linesep = "\n"
devnull = "/dev/null"
SEEK_SET = 0
SEEK_CUR = 1
SEEK_END = 2
F_OK = 0
X_OK = 1
W_OK = 2
R_OK = 4
EX_OK = 0
EX_USAGE = 64
EX_DATAERR = 65
EX_NOINPUT = 66
EX_UNAVAILABLE = 69
EX_SOFTWARE = 70
EX_OSERR = 71
EX_IOERR = 74
EX_TEMPFAIL = 75
EX_NOPERM = 77
EX_CONFIG = 78
O_RDONLY = 0
O_WRONLY = 1
O_RDWR = 2

Row = tuple[str, list[str], list[str]]

if sys.platform == "darwin":
    O_NONBLOCK = 4
    O_APPEND = 8
    O_SYNC = 128
    O_CREAT = 512
    O_TRUNC = 1024
    O_EXCL = 2048
else:
    O_CREAT = 64
    O_EXCL = 128
    O_TRUNC = 512
    O_APPEND = 1024
    O_NONBLOCK = 2048
    O_SYNC = 1052672


def folder_make(path: str, mode: int) -> int: ...


def folder_remove(path: str) -> int: ...


def folder_enter(path: str) -> int: ...


def path_remove(path: str) -> int: ...


def path_rename(src: str, dst: str) -> int: ...


def path_link(src: str, dst: str, is_symbolic: bool) -> int: ...


def path_mode(path: str, mode: int) -> int: ...


def path_owner(path: str, user: int, group: int) -> int: ...


def path_cut(path: str, size: int) -> int: ...


def path_allows(path: str, mode: int) -> bool: ...


def path_times(path: str, times: Raw[int], is_now: bool) -> int: ...


def process_known(which: int) -> int: ...


def process_group(of: int, is_session: bool) -> int: ...


def process_signal(of: int, signal: int, is_group: bool) -> int: ...


def process_mask(mask: int) -> int: ...


def process_nice(by: int) -> int: ...


def process_shell(command: str) -> int: ...


def process_leave(status: int) -> None: ...


def process_abort() -> None: ...


def process_login() -> str: ...


def process_become(path: str, words: str, pairs: str, has_pairs: bool) -> int: ...


def file_make(path: str, flags: int, mode: int) -> int: ...


def file_share(file: int) -> int: ...


def file_stand_for(file: int, other: int) -> int: ...


def file_pipe(into: Raw[int]) -> int: ...


def file_sync(file: int) -> int: ...


def file_mode(file: int, mode: int) -> int: ...


def random_fill(into: str, count: int) -> int: ...


def window_size(file: int, into: Raw[int]) -> int: ...


def _exit(status: int) -> NoReturn:
    process_leave(small(status))
    raise SystemExit(status)


def abort() -> NoReturn:
    process_abort()
    raise SystemExit(1)


def getpid() -> int:
    return process_known(0)


def getppid() -> int:
    return process_known(1)


def getuid() -> int:
    return process_known(2)


def geteuid() -> int:
    return process_known(3)


def getgid() -> int:
    return process_known(4)


def getegid() -> int:
    return process_known(5)


def setsid() -> None:
    done(process_known(6))


def cpu_count() -> int | None:
    found = process_known(7)
    return found if found > 0 else None


def getpgrp() -> int:
    return process_group(0, False)


def getpgid(pid: int) -> int:
    return done(process_group(small(pid), False))


def getsid(pid: int) -> int:
    return done(process_group(small(pid), True))


def kill(pid: int, signal: int) -> None:
    done(process_signal(small(pid), small(signal), False))


def killpg(pgid: int, signal: int) -> None:
    done(process_signal(small(pgid), small(signal), True))


def umask(mask: int) -> int:
    return process_mask(small(mask))


def nice(increment: int) -> int:
    found = process_nice(small(increment))
    if found == -1000:
        done(-1)
    return found


def getlogin() -> str:
    found = process_login()
    if not found:
        raise OSError("no login name")
    return found


def system(command: str) -> int:
    if "\0" in command:
        raise ValueError("embedded null byte")
    return process_shell(command)


def waitstatus_to_exitcode(status: int) -> int:
    ended = small(status) & 127
    if ended == 0:
        return (status >> 8) & 255
    if ended == 127:
        raise ValueError(f"process stopped by delivery of signal {(status >> 8) & 255}")
    return -ended


def strerror(code: int) -> str:
    return os_error_text(small(code))


def getenv(key: str) -> str | None:
    return environ.get(key)


def getenv__2[D](key: str, default: own[D]) -> str | D:
    return environ.get(key, default)


def fspath(path: str) -> str:
    return path


def getcwd() -> str:
    return here()


def chdir(path: str) -> None:
    done(folder_enter(checked(path, "chdir")), path)


def listdir(path: str | None = None) -> list[str]:
    return [found[1:] for found in list_folder("." if path is None else path, "listdir")]


def mkdir(path: str, mode: int = 0o777) -> None:
    done(folder_make(checked(path, "mkdir"), small(mode)), path)


def makedirs(name: str, mode: int = 0o777, exist_ok: bool = False) -> None:
    head, tail = path.split(name)
    if not tail:
        head, tail = path.split(head)
    if head and tail and not path.exists(head):
        try:
            makedirs(head, 0o777, exist_ok)
        except FileExistsError:
            pass
        if tail == curdir:
            return
    try:
        mkdir(name, mode)
    except OSError:
        if not exist_ok or not path.isdir(name):
            raise


def rmdir(path: str) -> None:
    done(folder_remove(checked(path, "rmdir")), path)


def removedirs(name: str) -> None:
    rmdir(name)
    head, tail = path.split(name)
    if not tail:
        head, tail = path.split(head)
    while head and tail:
        try:
            rmdir(head)
        except OSError:
            break
        head, tail = path.split(head)


def remove(path: str) -> None:
    done(path_remove(checked(path, "remove")), path)


def unlink(path: str) -> None:
    done(path_remove(checked(path, "unlink")), path)


def rename(src: str, dst: str) -> None:
    done_to(path_rename(checked(src, "rename"), checked(dst, "rename")), src, dst)


def replace(src: str, dst: str) -> None:
    done_to(path_rename(checked(src, "replace"), checked(dst, "replace")), src, dst)


def link(src: str, dst: str) -> None:
    done_to(path_link(checked(src, "link"), checked(dst, "link"), False), src, dst)


def symlink(src: str, dst: str, target_is_directory: bool = False) -> None:
    done_to(path_link(checked(src, "symlink"), checked(dst, "symlink"), True), src, dst)


def readlink(path: str) -> str:
    return target(path)


def chmod(path: str, mode: int) -> None:
    done(path_mode(checked(path, "chmod"), small(mode)), path)


def chown(path: str, uid: int, gid: int) -> None:
    done(path_owner(checked(path, "chown"), uid, gid), path)


def truncate(path: str, length: int) -> None:
    done(path_cut(checked(path, "truncate"), length), path)


def access(path: str, mode: int) -> bool:
    return path_allows(checked(path, "access"), small(mode))


def utime(path: str, times: tuple[float, float] | None = None, *, ns: tuple[int, int] | None = None) -> None:
    if times is not None and ns is not None:
        raise ValueError("utime: you may specify either 'times' or 'ns' but not both")
    given = [0, 0, 0, 0]
    if times is not None:
        given = [part for one in times for part in split_seconds(one)]
    elif ns is not None:
        given = [part for one in ns for part in divmod(one, 1000000000)]
    into: Raw[int] = raw_new(4)
    for at in range(4):
        raw_put(into, at, given[at])
    found = path_times(checked(path, "utime"), into, times is None and ns is None)
    raw_free(into)
    done(found, path)


def split_seconds(seconds: float) -> tuple[int, int]:
    whole = int(seconds // 1.0)
    rest = int((seconds - whole) * 1e9)
    return (whole + 1, rest - 1000000000) if rest >= 1000000000 else (whole, rest)


def open(path: str, flags: int, mode: int = 0o777) -> int:
    return done(file_make(checked(path, "open"), small(flags), small(mode)), path)


def read(fd: int, length: int) -> bytes:
    if length < 0:
        done(-22)
    whole = bytearray()
    whole.reserve(length)
    whole.size = done(file_read(small(fd), whole.text, 0, length))
    return whole.seen()


def write(fd: int, data: bytes | bytearray) -> int:
    given = bytes_seen(data)
    return done(file_write(small(fd), given.held, 0, len(given)))


def close(fd: int) -> None:
    done(file_close(small(fd)))


def dup(fd: int) -> int:
    return done(file_share(small(fd)))


def dup2(fd: int, fd2: int) -> int:
    return done(file_stand_for(small(fd), small(fd2)))


def pipe() -> tuple[int, int]:
    into: Raw[int] = raw_new(2)
    raw_put(into, 0, 0)
    raw_put(into, 1, 0)
    found = file_pipe(into)
    ends = (raw_at(into, 0), raw_at(into, 1))
    raw_free(into)
    done(found)
    return ends


def fsync(fd: int) -> None:
    done(file_sync(small(fd)))


def fchmod(fd: int, mode: int) -> None:
    done(file_mode(small(fd), small(mode)))


def isatty(fd: int) -> bool:
    return file_is_terminal(small(fd))


def urandom(size: int) -> bytes:
    if size < 0:
        raise ValueError("negative argument not allowed")
    whole = bytearray()
    whole.reserve(size)
    if size > 0:
        done(random_fill(whole.text, size))
    whole.size = size
    return whole.seen()


class terminal_size(NamedTuple):
    columns: int
    lines: int


def get_terminal_size(fd: int = 1) -> terminal_size:
    into: Raw[int] = raw_new(2)
    raw_put(into, 0, 0)
    raw_put(into, 1, 0)
    found = window_size(small(fd), into)
    columns, lines = raw_at(into, 0), raw_at(into, 1)
    raw_free(into)
    done(found)
    return terminal_size(columns, lines)


class stat_result:
    st_mode: int
    st_ino: int
    st_dev: int
    st_nlink: int
    st_uid: int
    st_gid: int
    st_size: int
    st_atime: float
    st_mtime: float
    st_ctime: float
    st_atime_ns: int
    st_mtime_ns: int
    st_ctime_ns: int
    st_birthtime: float
    st_blocks: int
    st_blksize: int

    def __init__(self, parts: list[int]) -> None:
        self.st_mode = parts[0]
        self.st_ino = parts[1]
        self.st_dev = parts[2]
        self.st_nlink = parts[3]
        self.st_uid = parts[4]
        self.st_gid = parts[5]
        self.st_size = parts[6]
        self.st_atime = parts[7] + 1e-9 * parts[8]
        self.st_mtime = parts[9] + 1e-9 * parts[10]
        self.st_ctime = parts[11] + 1e-9 * parts[12]
        self.st_atime_ns = parts[7] * 1000000000 + parts[8]
        self.st_mtime_ns = parts[9] * 1000000000 + parts[10]
        self.st_ctime_ns = parts[11] * 1000000000 + parts[12]
        self.st_birthtime = parts[13] + 1e-9 * parts[14]
        self.st_blocks = parts[15]
        self.st_blksize = parts[16]


def stat(path: str, *, follow_symlinks: bool = True) -> stat_result:
    parts = stat_parts(checked(path, "stat"), follow_symlinks)
    done(parts[0], path)
    return stat_result(parts)


def lstat(path: str) -> stat_result:
    parts = stat_parts(checked(path, "lstat"), False)
    done(parts[0], path)
    return stat_result(parts)


class DirEntry[T]:
    name: str
    path: str

    def __init__(self, name: str, path: str, kind: str) -> None:
        self.name = name
        self.path = path
        self.__kind: str = kind

    def __repr__(self) -> str:
        return f"<DirEntry {self.name!r}>"

    def __fspath__(self) -> str:
        return self.path

    def __is(self, letter: str, kind: int, follow: bool) -> bool:
        if self.__kind == "?" or (follow and self.__kind == "l"):
            return is_kind(self.path, kind, follow)
        return self.__kind == letter

    def is_dir(self, *, follow_symlinks: bool = True) -> bool:
        return self.__is("d", FOLDER, follow_symlinks)

    def is_file(self, *, follow_symlinks: bool = True) -> bool:
        return self.__is("f", FILE, follow_symlinks)

    def is_symlink(self) -> bool:
        return self.__is("l", LINK, False)

    def inode(self) -> int:
        return lstat(self.path).st_ino

    def stat(self, *, follow_symlinks: bool = True) -> stat_result:
        return stat(self.path, follow_symlinks=follow_symlinks)


class ScandirIterator:
    def __init__(self, left: own[list[DirEntry[str]]]) -> None:
        self.__left: list[DirEntry[str]] = left

    def __iter__(self) -> Self:
        return self

    def __next__(self: inout[Self]) -> DirEntry[str]:
        if not self.__left:
            raise StopIteration
        return self.__left.pop()

    def __enter__(self) -> Self:
        return self

    def __exit__(self: inout[Self], *exc: object) -> None:
        self.close()

    def close(self: inout[Self]) -> None:
        self.__left.clear()


def scandir(path: str | None = None) -> ScandirIterator:
    home = "." if path is None else path
    found = list_folder(home, "scandir")
    found.reverse()
    lead = home if home.endswith("/") or not home else f"{home}/"
    return ScandirIterator([DirEntry(one[1:], lead + one[1:], one[0]) for one in found])


def go_below(left: inout[list[tuple[str, bool]]], base: str, folders: list[str], followlinks: bool) -> None:
    for name in reversed(folders):
        inner = path.join(base, name)
        if followlinks or not path.islink(inner):
            left.append((inner, False))


class Walk:
    def __init__(
        self, top: str, topdown: bool, onerror: Callable[[OSError], None] | None, followlinks: bool
    ) -> None:
        self.left: list[tuple[str, bool]] = [(top, False)]
        self.kept: list[Row] = []
        self.row: Row = ("", [], [])
        self.topdown: bool = topdown
        self.onerror: Callable[[OSError], None] | None = onerror
        self.followlinks: bool = followlinks

    def read(self: inout[Self], base: str) -> bool:
        folders: list[str] = []
        others: list[str] = []
        try:
            found = list_folder(base, "scandir")
        except OSError as e:
            tell = self.onerror
            if tell is not None:
                tell(e)
            return False
        for one in found:
            name = one[1:]
            is_folder = one[0] == "d" or (one[0] in "l?" and path.isdir(path.join(base, name)))
            (folders if is_folder else others).append(name)
        self.row = (base, folders, others)
        return True

    def next_spot(self: inout[Self], at: int) -> int:
        if self.topdown:
            go_below(self.left, self.row[0], self.row[1], self.followlinks)
        while self.left:
            base, is_read = self.left.pop()
            if is_read:
                self.row = self.kept.pop()
                return 0
            if self.read(base):
                if self.topdown:
                    return 0
                self.left.append((base, True))
                go_below(self.left, base, self.row[1], self.followlinks)
                row, self.row = self.row, ("", [], [])
                self.kept.append(row)
        return -1

    def at_spot(self, at: int) -> borrow[Row]:
        return self.row

    def __iter__(self) -> Self:
        return self

    def __next__(self: inout[Self]) -> borrow[Row]:
        if self.next_spot(0) < 0:
            raise StopIteration
        return self.row


def walk(
    top: str,
    topdown: bool = True,
    onerror: Callable[[OSError], None] | None = None,
    followlinks: bool = False,
) -> Walk:
    checked(top, "scandir")
    return Walk(top, topdown, onerror, followlinks)


def words_of(given: Sequence[str], subject: str) -> str:
    if not given:
        raise ValueError(f"{subject} must not be empty")
    if not given[0]:
        raise ValueError(f"{subject} first element cannot be empty")
    return joined([word for word in given])


def joined(words: list[str]) -> str:
    for word in words:
        if "\0" in word:
            raise ValueError("embedded null byte")
    return "\0".join(words)


def pairs_of(env: dict[str, str]) -> str:
    for key in env:
        if not key or "=" in key[1:]:
            raise ValueError("illegal environment variable name")
    return joined([f"{key}={value}" for key, value in env.items()])


def become(file: str, words: str, pairs: str, has_pairs: bool) -> NoReturn:
    found = process_become(checked(file, "execve"), words, pairs, has_pairs)
    raise os_error(-found, os_error_text(-found))


def execv(path: str, argv: Sequence[str]) -> NoReturn:
    become(path if "/" in path else f"./{path}", words_of(argv, "execv() arg 2"), "", False)


def execve(path: str, argv: Sequence[str], env: dict[str, str]) -> NoReturn:
    become(path if "/" in path else f"./{path}", words_of(argv, "execve: argv"), pairs_of(env), True)


def execvp(file: str, args: Sequence[str]) -> NoReturn:
    become(file, words_of(args, "execv() arg 2"), "", False)


def execvpe(file: str, args: Sequence[str], env: dict[str, str]) -> NoReturn:
    become(file, words_of(args, "execve: argv"), pairs_of(env), True)
