from __future__ import annotations

import os
import sys
from collections.abc import Callable
from typing import Final, NamedTuple

from typethon import inout
from typethon.libraries.pathlib.patterns.definitions import wild
from typethon.libraries.zipfile.definitions import ZIP_DEFLATED, ZipFile, is_zipfile, normal

PYTHON: Final = 311
TARS = (".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz")
BY_TARFILE = "typethon unpacks a tar file by `with tarfile.open(name) as tar: tar.extractall(folder)`"


class Error(OSError):
    pass


class SameFileError(Error):
    pass


class SpecialFileError(OSError):
    pass


class ReadError(OSError):
    pass


class usage(NamedTuple):
    total: int
    used: int
    free: int


class terminal_size(NamedTuple):
    columns: int
    lines: int


def basename(path: str) -> str:
    return path.rstrip("/").rpartition("/")[2]


def joined(folder: str, name: str) -> str:
    return folder + name if folder == "" or folder.endswith("/") else folder + "/" + name


def kind_of(path: str, follow: bool) -> int:
    try:
        return ttw__native_fs_kind(path, follow)
    except OSError:
        return 0


def inside(src: str, dst: str) -> str:
    return joined(dst, basename(src)) if kind_of(dst, True) == 2 else dst


def is_link(path: str) -> bool:
    return kind_of(path, False) == 3


def is_pipe(path: str) -> bool:
    if kind_of(path, True) != 4:
        return False
    ttw__native_fs_stat(path, True)
    return (ttw__native_fs_stat_part(0) & 0o170000) == 0o010000


def copyfile(src: str, dst: str, *, follow_symlinks: bool = True) -> str:
    if ttw__native_fs_same(src, dst):
        raise SameFileError(f"{src!r} and {dst!r} are the same file")
    for path in (src, dst):
        if is_pipe(path):
            raise SpecialFileError(f"`{path}` is a named pipe")
    if not follow_symlinks and is_link(src):
        ttw__native_fs_symlink(ttw__native_fs_readlink(src), dst)
        return dst
    try:
        ttw__native_fs_copyfile(src, dst)
    except IsADirectoryError as e:
        if kind_of(src, True) != 2 and kind_of(dst, True) == 0:
            raise FileNotFoundError(f"Directory does not exist: {dst}") from e
        raise
    return dst


def copied_status(src: str, dst: str, follow_symlinks: bool, timed: bool) -> None:
    follow = follow_symlinks or not is_link(src) or not is_link(dst)
    ttw__native_fs_copystat(src, dst, follow, timed)


def copymode(src: str, dst: str, *, follow_symlinks: bool = True) -> None:
    copied_status(src, dst, follow_symlinks, False)


def copystat(src: str, dst: str, *, follow_symlinks: bool = True) -> None:
    copied_status(src, dst, follow_symlinks, True)


def copy(src: str, dst: str, *, follow_symlinks: bool = True) -> str:
    target = inside(src, dst)
    copyfile(src, target, follow_symlinks=follow_symlinks)
    copymode(src, target, follow_symlinks=follow_symlinks)
    return target


def copy2(src: str, dst: str, *, follow_symlinks: bool = True) -> str:
    target = inside(src, dst)
    copyfile(src, target, follow_symlinks=follow_symlinks)
    copystat(src, target, follow_symlinks=follow_symlinks)
    return target


def names_in(folder: str) -> list[str]:
    out: list[str] = []
    for i in range(ttw__native_fs_scan(folder)):
        out.append(ttw__native_fs_scan_name(i))
    ttw__native_fs_scan_free()
    return out


def names_below(folder: str) -> list[str]:
    try:
        return names_in(folder)
    except OSError:
        return []


def make_folder(path: str, exist_ok: bool) -> None:
    head = path.rstrip("/").rpartition("/")[0]
    if head != "" and kind_of(head, True) == 0:
        make_folder(head, True)
    try:
        ttw__native_fs_mkdir(path, 0o777)
    except OSError:
        if not exist_ok or kind_of(path, True) != 2:
            raise


def ignore_patterns(*patterns: str) -> Callable[[str, list[str]], set[str]]:
    kept = list(patterns)

    def ignored(path: str, names: list[str]) -> set[str]:
        found: set[str] = set()
        for name in names:
            for pattern in kept:
                if wild(name, pattern):
                    found.add(name)
        return found

    return ignored


class TreeCopy:
    def __init__(self, links: bool, dangling: bool, merge: bool) -> None:
        self.links: bool = links
        self.dangling: bool = dangling
        self.merge: bool = merge
        self.errors: list[tuple[str, str, str]] = []


def copied_entry(
    source: str,
    target: str,
    ignore: Callable[[str, list[str]], set[str]] | None,
    copy_function: Callable[[str, str], str] | None,
    job: inout[TreeCopy],
) -> None:
    link = is_link(source)
    if link and job.links:
        ttw__native_fs_symlink(ttw__native_fs_readlink(source), target)
        copystat(source, target, follow_symlinks=False)
    elif link and job.dangling and kind_of(ttw__native_fs_readlink(source), True) == 0:
        return
    elif kind_of(source, True) == 2:
        copied_tree(source, target, ignore, copy_function, job)
    elif copy_function is None:
        copy2(source, target)
    else:
        copy_function(source, target)


def copied_tree(
    src: str,
    dst: str,
    ignore: Callable[[str, list[str]], set[str]] | None,
    copy_function: Callable[[str, str], str] | None,
    job: inout[TreeCopy],
) -> None:
    names = names_in(src)
    skipped: set[str] = set()
    if ignore is not None:
        skipped = ignore(src, names)
    make_folder(dst, job.merge)
    for name in names:
        if name in skipped:
            continue
        source, target = joined(src, name), joined(dst, name)
        try:
            copied_entry(source, target, ignore, copy_function, job)
        except OSError as why:
            job.errors.append((source, target, str(why)))
    try:
        copystat(src, dst)
    except OSError as why:
        job.errors.append((src, dst, str(why)))


def copytree(
    src: str,
    dst: str,
    symlinks: bool = False,
    ignore: Callable[[str, list[str]], set[str]] | None = None,
    copy_function: Callable[[str, str], str] | None = None,
    ignore_dangling_symlinks: bool = False,
    dirs_exist_ok: bool = False,
) -> str:
    job = TreeCopy(symlinks, ignore_dangling_symlinks, dirs_exist_ok)
    copied_tree(src, dst, ignore, copy_function, job)
    if len(job.errors) > 0:
        raise Error(f"{job.errors}")
    return dst


def rmtree(path: str, ignore_errors: bool = False) -> None:
    ttw__native_fs_rmtree(path, ignore_errors, PYTHON >= 312, PYTHON >= 313, False)


def folders_of(path: str) -> str:
    parts: list[str] = []
    for part in (path if path.startswith("/") else ttw__native_fs_getcwd() + "/" + path).split("/"):
        if part == "..":
            if len(parts) > 0:
                parts.pop()
        elif part != "" and part != ".":
            parts.append(part + "/")
    return "/" + "".join(parts)


def moved_tree(src: str, dst: str, target: str, copy_function: Callable[[str, str], str] | None) -> None:
    if folders_of(dst).startswith(folders_of(src)):
        raise Error(f"Cannot move a directory '{src}' into itself '{dst}'.")
    copytree(src, target, True, None, copy_function)
    ttw__native_fs_rmtree(src, False, PYTHON >= 312, PYTHON >= 313, False)


def moved_file(src: str, target: str, copy_function: Callable[[str, str], str] | None) -> None:
    if is_link(src):
        ttw__native_fs_symlink(ttw__native_fs_readlink(src), target)
    elif copy_function is None:
        copy2(src, target)
    else:
        copy_function(src, target)
    ttw__native_fs_unlink(src)


def move(src: str, dst: str, copy_function: Callable[[str, str], str] | None = None) -> str:
    if kind_of(dst, True) == 2 and ttw__native_fs_same(src, dst) and not is_link(src):
        ttw__native_fs_rename(src, dst)
        return dst
    target = inside(src, dst)
    if target != dst and kind_of(target, True) != 0:
        raise Error(f"Destination path '{target}' already exists")
    try:
        ttw__native_fs_rename(src, target)
    except OSError:
        if kind_of(src, False) == 2:
            moved_tree(src, dst, target, copy_function)
        else:
            moved_file(src, target, copy_function)
    return target


def usable(path: str, mode: int) -> bool:
    return kind_of(path, True) not in (0, 2) and ttw__native_fs_access(path, mode)


def search_path() -> str:
    given = os.environ.get("PATH")
    if given is not None:
        return given
    return "/usr/bin:/bin:/usr/sbin:/sbin" if sys.platform == "darwin" else "/bin:/usr/bin"


def which(cmd: str, mode: int = 1, path: str | None = None) -> str | None:
    if "/" in cmd:
        return cmd if usable(cmd, mode) else None
    searched = search_path() if path is None else path
    if searched == "":
        return None
    for folder in searched.split(":"):
        found = joined(folder, cmd)
        if usable(found, mode):
            return found
    return None


def account_number(given: int | str | None, group: bool) -> int:
    if given is None:
        return -1
    if isinstance(given, int):
        return given
    known = ttw__native_fs_account_id(given, group)
    if known < 0:
        raise LookupError(f"no such {'group' if group else 'user'}: {given!r}")
    return known


def chown(path: str, user: int | str | None = None, group: int | str | None = None) -> None:
    if user is None and group is None:
        raise ValueError("user and/or group must be set")
    owner = account_number(user, False)
    ttw__native_fs_chown(path, owner, account_number(group, True))


def disk_usage(path: str) -> usage:
    ttw__native_fs_space(path)
    return usage(ttw__native_fs_stat_part(0), ttw__native_fs_stat_part(1), ttw__native_fs_stat_part(2))


def environment_number(name: str) -> int:
    try:
        return int(os.environ.get(name) or "0")
    except ValueError:
        return 0


def get_terminal_size(fallback: tuple[int, int] = (80, 24)) -> terminal_size:
    columns, lines = environment_number("COLUMNS"), environment_number("LINES")
    if columns > 0 and lines > 0:
        return terminal_size(columns, lines)
    try:
        shown = ttw__native_fs_terminal(1)
    except OSError:
        shown = 0
    wide, high = shown // 65536, shown % 65536
    return terminal_size(
        columns if columns > 0 else wide if wide > 0 else fallback[0],
        lines if lines > 0 else high if high > 0 else fallback[1],
    )


def zipped_tree(archive: inout[ZipFile], folder: str, inner: str) -> None:
    names = names_below(folder)
    below = [name for name in names if kind_of(joined(folder, name), True) == 2]
    for name in sorted(below):
        archive.write(joined(folder, name), joined(inner, name))
    for name in names:
        if kind_of(joined(folder, name), True) == 1:
            archive.write(joined(folder, name), joined(inner, name))
    for name in below:
        if not is_link(joined(folder, name)):
            zipped_tree(archive, joined(folder, name), joined(inner, name))


def absolute(path: str) -> str:
    return normal(path if path.startswith("/") else joined(ttw__native_fs_getcwd(), path))


def make_archive(base_name: str, format: str, root_dir: str | None = None, base_dir: str | None = None) -> str:
    if format != "zip":
        raise ValueError(f"unknown archive format '{format}'")
    if root_dir is not None:
        names_in(root_dir)
    inner = normal(base_dir if base_dir is not None else ".")
    folder = normal(inner if root_dir is None else joined(root_dir, inner))
    above = base_name.rpartition("/")[0]
    if above != "" and kind_of(above, True) == 0:
        make_folder(above, False)
    name = base_name + ".zip"
    with ZipFile(name, "w", ZIP_DEFLATED) as archive:
        if inner != ".":
            archive.write(folder, inner)
        zipped_tree(archive, folder, inner)
    return name if root_dir is None else absolute(name)


def stays_inside(name: str) -> bool:
    return not name.startswith("/") and ".." not in name.split("/")


def unpack_archive(filename: str, extract_dir: str | None = None, format: str | None = None) -> None:
    if format is not None and format != "zip":
        raise ValueError(f"Unknown unpack format '{format}'")
    if format is None and filename.endswith(TARS):
        raise NotImplementedError(BY_TARFILE)
    if format is None and not filename.endswith(".zip"):
        raise ReadError(f"Unknown archive format '{filename}'")
    if not is_zipfile(filename):
        raise ReadError(f"{filename} is not a zip file")
    folder = extract_dir if extract_dir is not None else ttw__native_fs_getcwd()
    with ZipFile(filename) as archive:
        archive.extractall(folder, [name for name in archive.namelist() if stays_inside(name)])


__all__ = [
    "Error",
    "ReadError",
    "SameFileError",
    "SpecialFileError",
    "chown",
    "copy",
    "copy2",
    "copyfile",
    "copymode",
    "copystat",
    "copytree",
    "disk_usage",
    "get_terminal_size",
    "ignore_patterns",
    "make_archive",
    "move",
    "rmtree",
    "unpack_archive",
    "which",
]
