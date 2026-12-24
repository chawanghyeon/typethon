from __future__ import annotations

from typing import Final

ST_MODE: Final = 0
ST_INO: Final = 1
ST_DEV: Final = 2
ST_NLINK: Final = 3
ST_UID: Final = 4
ST_GID: Final = 5
ST_SIZE: Final = 6
ST_ATIME: Final = 7
ST_MTIME: Final = 8
ST_CTIME: Final = 9
S_IFSOCK: Final = 0o140000
S_IFLNK: Final = 0o120000
S_IFREG: Final = 0o100000
S_IFBLK: Final = 0o60000
S_IFDIR: Final = 0o40000
S_IFCHR: Final = 0o20000
S_IFIFO: Final = 0o10000
S_ISUID: Final = 0o4000
S_ENFMT: Final = 0o2000
S_ISGID: Final = 0o2000
S_ISVTX: Final = 0o1000
S_IRWXU: Final = 0o700
S_IREAD: Final = 0o400
S_IRUSR: Final = 0o400
S_IWRITE: Final = 0o200
S_IWUSR: Final = 0o200
S_IEXEC: Final = 0o100
S_IXUSR: Final = 0o100
S_IRWXG: Final = 0o70
S_IRGRP: Final = 0o40
S_IWGRP: Final = 0o20
S_IXGRP: Final = 0o10
S_IRWXO: Final = 0o7
S_IROTH: Final = 0o4
S_IWOTH: Final = 0o2
S_IXOTH: Final = 0o1


def S_IMODE(mode: int) -> int:
    return mode & 0o7777


def S_IFMT(mode: int) -> int:
    return mode & 0o170000


def S_ISDIR(mode: int) -> bool:
    return S_IFMT(mode) == S_IFDIR


def S_ISCHR(mode: int) -> bool:
    return S_IFMT(mode) == S_IFCHR


def S_ISBLK(mode: int) -> bool:
    return S_IFMT(mode) == S_IFBLK


def S_ISREG(mode: int) -> bool:
    return S_IFMT(mode) == S_IFREG


def S_ISFIFO(mode: int) -> bool:
    return S_IFMT(mode) == S_IFIFO


def S_ISLNK(mode: int) -> bool:
    return S_IFMT(mode) == S_IFLNK


def S_ISSOCK(mode: int) -> bool:
    return S_IFMT(mode) == S_IFSOCK


def kind(mode: int) -> str:
    kinds = {
        S_IFREG: "-",
        S_IFDIR: "d",
        S_IFLNK: "l",
        S_IFBLK: "b",
        S_IFCHR: "c",
        S_IFIFO: "p",
        S_IFSOCK: "s",
    }
    return kinds.get(S_IFMT(mode), "?")


def allowed(mode: int, shift: int, special: int, letter: str) -> str:
    bits = mode >> shift
    read = "r" if bits & 4 else "-"
    write = "w" if bits & 2 else "-"
    if mode & special:
        return read + write + (letter if bits & 1 else letter.upper())
    return read + write + ("x" if bits & 1 else "-")


def filemode(mode: int) -> str:
    owner = allowed(mode, 6, S_ISUID, "s")
    group = allowed(mode, 3, S_ISGID, "s")
    return kind(mode) + owner + group + allowed(mode, 0, S_ISVTX, "t")


__all__ = [
    "ST_ATIME",
    "ST_CTIME",
    "ST_DEV",
    "ST_GID",
    "ST_INO",
    "ST_MODE",
    "ST_MTIME",
    "ST_NLINK",
    "ST_SIZE",
    "ST_UID",
    "S_ENFMT",
    "S_IEXEC",
    "S_IFBLK",
    "S_IFCHR",
    "S_IFDIR",
    "S_IFIFO",
    "S_IFLNK",
    "S_IFMT",
    "S_IFREG",
    "S_IFSOCK",
    "S_IMODE",
    "S_IREAD",
    "S_IRGRP",
    "S_IROTH",
    "S_IRUSR",
    "S_IRWXG",
    "S_IRWXO",
    "S_IRWXU",
    "S_ISBLK",
    "S_ISCHR",
    "S_ISDIR",
    "S_ISFIFO",
    "S_ISGID",
    "S_ISLNK",
    "S_ISREG",
    "S_ISSOCK",
    "S_ISUID",
    "S_ISVTX",
    "S_IWGRP",
    "S_IWOTH",
    "S_IWRITE",
    "S_IWUSR",
    "S_IXGRP",
    "S_IXOTH",
    "S_IXUSR",
    "filemode",
]
