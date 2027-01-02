import os
import sys
import tarfile
import zipfile
from collections.abc import Callable
from typing import NamedTuple

from _patterns import fits
from _system import FOLDER, LINK, checked, done, is_kind, owner_number, stat_parts
from _trees import remove_tree
from tarfile import TarInfo
from typethon import Raw, inout

__all__ = [
    "Error",
    "ReadError",
    "SameFileError",
    "SpecialFileError",
    "chown",
    "copy",
    "copy2",
    "copyfile",
    "copyfileobj",
    "copymode",
    "copystat",
    "copytree",
    "disk_usage",
    "get_archive_formats",
    "get_terminal_size",
    "get_unpack_formats",
    "ignore_patterns",
    "make_archive",
    "move",
    "rmtree",
    "unpack_archive",
    "which",
]

PIPE = 0o010000
CHUNK = 262144

Faults = list[tuple[str, str, str]]
Copier = Callable[[str, str], str]


def file_copy(source: int, target: int) -> int: ...


def path_extras(source: str, target: str) -> int: ...


def disk_sizes(path: str, into: Raw[int]) -> int: ...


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


def copyfileobj[R, W](fsrc: inout[R], fdst: inout[W], length: int = 0) -> None:
    size = CHUNK if length == 0 else length
    part = fsrc.read(size)
    while len(part) > 0:
        fdst.write(part)
        part = fsrc.read(size)


def same_file(src: str, dst: str) -> bool:
    try:
        return os.path.samefile(src, dst)
    except OSError:
        return False


def copyfile[D: AnyPath](src: AnyPath, dst: D, *, follow_symlinks: bool = True) -> D:
    source, target = fspath(src), fspath(dst)
    if same_file(source, target):
        raise SameFileError(f"{src!r} and {dst!r} are the same file")
    for one in (source, target):
        if is_kind(one, PIPE, True):
            raise SpecialFileError(f"`{one}` is a named pipe")
    if not follow_symlinks and is_kind(source, LINK, False):
        os.symlink(os.readlink(source), target)
        return dst
    opened = open__bytes(source, "rb")
    try:
        with open__bytes(target, "wb") as out:
            done(file_copy(opened.fileno(), out.fileno()))
    except IsADirectoryError:
        if os.path.exists(target):
            raise
        raise os_error(2, f"Directory does not exist: {target}", None)
    return dst


def both_links(src: str, dst: str) -> bool:
    return is_kind(src, LINK, False) and is_kind(dst, LINK, False)


def copymode(src: AnyPath, dst: AnyPath, *, follow_symlinks: bool = True) -> None:
    if follow_symlinks or not both_links(fspath(src), fspath(dst)):
        os.chmod(dst, os.stat(src).st_mode & 0o7777)


def copystat(src: AnyPath, dst: AnyPath, *, follow_symlinks: bool = True) -> None:
    source, target = fspath(src), fspath(dst)
    if not follow_symlinks and both_links(source, target):
        return
    known = os.stat(source)
    os.utime(target, ns=(known.st_atime_ns, known.st_mtime_ns))
    os.chmod(target, known.st_mode & 0o7777)
    done(path_extras(source, target), target)


def inside(src: str, dst: str) -> str:
    return os.path.join(dst, os.path.basename(src)) if os.path.isdir(dst) else dst


def copy[D: AnyPath](src: AnyPath, dst: D, *, follow_symlinks: bool = True) -> D | str:
    target = inside(fspath(src), fspath(dst))
    copyfile(src, target, follow_symlinks=follow_symlinks)
    copymode(src, target, follow_symlinks=follow_symlinks)
    return dst if target == fspath(dst) else target


def copy2[D: AnyPath](src: AnyPath, dst: D, *, follow_symlinks: bool = True) -> D | str:
    target = inside(fspath(src), fspath(dst))
    copyfile(src, target, follow_symlinks=follow_symlinks)
    copystat(src, target, follow_symlinks=follow_symlinks)
    return dst if target == fspath(dst) else target


def ignore_patterns(*patterns: str) -> Callable[[str, list[str]], set[str]]:
    def ignored(folder: str, names: list[str]) -> set[str]:
        return {name for name in names if any([fits(name, pattern) for pattern in patterns])}

    return ignored


class TreeCopy:
    def __init__(self, keeps_links: bool, skips_lost: bool, joins: bool) -> None:
        self.keeps_links: bool = keeps_links
        self.skips_lost: bool = skips_lost
        self.joins: bool = joins
        self.faults: Faults = []


def entry_copied(
    work: inout[TreeCopy],
    src: str,
    dst: str,
    ignore: Callable[[str, list[str]], set[str]] | None,
    copier: Copier | None,
) -> None:
    if is_kind(src, LINK, False):
        aim = os.readlink(src)
        if work.keeps_links:
            os.symlink(aim, dst)
            return
        if work.skips_lost and not os.path.exists(aim):
            return
    if os.path.isdir(src):
        tree_copied(work, src, dst, ignore, copier)
    elif copier is None:
        copy2(src, dst)
    else:
        copier(src, dst)


def tree_copied(
    work: inout[TreeCopy],
    src: str,
    dst: str,
    ignore: Callable[[str, list[str]], set[str]] | None,
    copier: Copier | None,
) -> None:
    names = os.listdir(src)
    skipped: set[str] = set() if ignore is None else ignore(src, names)
    os.makedirs(dst, exist_ok=work.joins)
    for name in names:
        if name in skipped:
            continue
        source, target = os.path.join(src, name), os.path.join(dst, name)
        try:
            entry_copied(work, source, target, ignore, copier)
        except OSError as error:
            work.faults.append((source, target, str(error)))
    try:
        copystat(src, dst)
    except OSError as error:
        work.faults.append((src, dst, str(error)))


def copytree[D: AnyPath](
    src: AnyPath,
    dst: D,
    symlinks: bool = False,
    ignore: Callable[[str, list[str]], set[str]] | None = None,
    copy_function: Copier | None = None,
    ignore_dangling_symlinks: bool = False,
    dirs_exist_ok: bool = False,
) -> D:
    work = TreeCopy(symlinks, ignore_dangling_symlinks, dirs_exist_ok)
    tree_copied(work, fspath(src), fspath(dst), ignore, copy_function)
    if len(work.faults) > 0:
        raise Error(f"{work.faults}")
    return dst


def rmtree(path: AnyPath, ignore_errors: bool = False) -> None:
    remove_tree(path, ignore_errors, False)


def holds(src: str, dst: str) -> bool:
    outer, inner = [os.path.realpath(one).rstrip("/") + "/" for one in (src, dst)]
    return inner.startswith(outer)


def moved_across(src: str, dst: str, target: str, copier: Copier | None) -> None:
    if is_kind(src, LINK, False):
        os.symlink(os.readlink(src), target)
        os.unlink(src)
    elif os.path.isdir(src):
        if holds(src, dst):
            raise Error(f"Cannot move a directory '{src}' into itself '{dst}'.")
        if sys.platform == "darwin" and not os.access(src, os.W_OK) and len(os.listdir(src)) > 0:
            raise PermissionError(f"Cannot move the non-empty directory '{src}': Lacking write permission to '{src}'.")
        copytree(src, target, symlinks=True, copy_function=copier)
        rmtree(src)
    else:
        if copier is None:
            copy2(src, target)
        else:
            copier(src, target)
        os.unlink(src)


def move[D: AnyPath](src: AnyPath, dst: D, copy_function: Copier | None = None) -> D | str:
    source, given = fspath(src), fspath(dst)
    target = given
    if os.path.isdir(given):
        if same_file(source, given) and not is_kind(source, LINK, False):
            os.rename(source, given)
            return dst
        target = os.path.join(given, os.path.basename(source.rstrip("/")))
        if os.path.exists(target):
            raise Error(f"Destination path '{target}' already exists")
    try:
        os.rename(source, target)
    except OSError:
        moved_across(source, given, target, copy_function)
    return dst if target == given else target


def account(given: int | str | None, is_group: bool) -> int:
    if given is None:
        return -1
    if isinstance(given, int):
        return given
    number = owner_number(given, is_group)
    if number < 0:
        raise LookupError(f"no such {'group' if is_group else 'user'}: {given!r}")
    return number


def chown(path: AnyPath, user: int | str | None = None, group: int | str | None = None) -> None:
    if user is None and group is None:
        raise ValueError("user and/or group must be set")
    os.chown(path, account(user, False), account(group, True))


def disk_usage(path: AnyPath) -> usage:
    into: Raw[int] = raw_new(3)
    for at in range(3):
        raw_put(into, at, 0)
    found = disk_sizes(checked(path, "statvfs"), into)
    total, free, available = raw_at(into, 0), raw_at(into, 1), raw_at(into, 2)
    raw_free(into)
    done(found, path)
    return usage(total, total - free, available)


def number_named(name: str) -> int:
    try:
        return int(os.environ.get(name, "0"))
    except ValueError:
        return 0


def get_terminal_size(fallback: tuple[int, int] = (80, 24)) -> os.terminal_size:
    columns, lines = number_named("COLUMNS"), number_named("LINES")
    if columns <= 0 or lines <= 0:
        known = os.terminal_size(0, 0)
        try:
            known = os.get_terminal_size(1)
        except OSError:
            known = os.terminal_size(fallback[0], fallback[1])
        if columns <= 0:
            columns = known.columns if known.columns != 0 else fallback[0]
        if lines <= 0:
            lines = known.lines if known.lines != 0 else fallback[1]
    return os.terminal_size(columns, lines)


def runs(path: str, mode: int) -> bool:
    return os.access(path, mode) and not is_kind(path, FOLDER, True)


def which(cmd: AnyPath, mode: int = 1, path: AnyPath | None = None) -> str | None:
    folder, name = os.path.split(fspath(cmd))
    if folder != "":
        found = os.path.join(folder, name)
        return found if runs(found, mode) else None
    searched = os.environ.get("PATH", "/bin:/usr/bin") if path is None else fspath(path)
    if searched == "":
        return None
    for one in searched.split(":"):
        found = os.path.join(one, name)
        if runs(found, mode):
            return found
    return None


def set_owner(info: TarInfo, owner: str | None, group: str | None) -> TarInfo:
    if group is not None and account_known(group, True):
        info.gid = account(group, True)
        info.gname = group
    if owner is not None and account_known(owner, False):
        info.uid = account(owner, False)
        info.uname = owner
    return info


def account_known(name: str, is_group: bool) -> bool:
    return owner_number(name, is_group) >= 0


def tar_made(base: str, folder: str, packing: str, root: str | None, owner: str | None, group: str | None) -> str:
    name = f"{base}.tar.{packing}" if packing != "" else f"{base}.tar"
    with tarfile.open(name, f"w|{packing}") as tar:
        tar.add(folder if root is None else os.path.join(root, folder), folder, filter=lambda info: set_owner(info, owner, group))
    return name


def zip_made(base: str, folder: str, root: str | None) -> str:
    name = f"{base}.zip"
    with zipfile.ZipFile(name, "w", zipfile.ZIP_DEFLATED) as made:
        source = os.path.normpath(folder if root is None else os.path.join(root, folder))
        if os.path.normpath(folder) != ".":
            made.write(source, os.path.normpath(folder))
        for at, folders, names in os.walk(source):
            shown = os.path.normpath(at if root is None else os.path.relpath(at, root))
            for part in sorted(folders):
                made.write(os.path.join(at, part), os.path.join(shown, part))
            for part in names:
                path = os.path.normpath(os.path.join(at, part))
                if os.path.isfile(path):
                    made.write(path, os.path.join(shown, part))
    return name


def must_pack(format: str, kind: str) -> None:
    if format in ("bztar", "xztar", "zstdtar"):
        raise NotImplementedError(f"typethon makes and reads `tar`, `gztar` and `zip` archives, not {format}")
    if format not in ("tar", "gztar", "zip"):
        raise ValueError(f"unknown archive format '{format}'" if kind == "make" else f"Unknown unpack format '{format}'")


def make_archive(
    base_name: AnyPath,
    format: str,
    root_dir: AnyPath | None = None,
    base_dir: AnyPath | None = None,
    verbose: bool = False,
    dry_run: bool = False,
    owner: str | None = None,
    group: str | None = None,
) -> str:
    must_pack(format, "make")
    base = fspath(base_name)
    folder = "." if base_dir is None else fspath(base_dir)
    root = None if root_dir is None else fspath(root_dir)
    if root is not None and os.stat(root).st_mode & 0o170000 != 0o040000:
        raise NotADirectoryError(20, "Not a directory", root)
    above = os.path.dirname(base)
    if above != "" and not os.path.exists(above) and not dry_run:
        os.makedirs(above)
    if dry_run:
        made = base + {"tar": ".tar", "gztar": ".tar.gz"}.get(format, ".zip")
    elif format == "zip":
        made = zip_made(base, folder, root)
    else:
        made = tar_made(base, folder, "gz" if format == "gztar" else "", root, owner, group)
    return made if root is None else os.path.abspath(made)


def kind_of_archive(name: str) -> str:
    endings = [
        ("tar", [".tar"]),
        ("zip", [".zip"]),
        ("gztar", [".tar.gz", ".tgz"]),
        ("bztar", [".tar.bz2", ".tbz2"]),
        ("xztar", [".tar.xz", ".txz"]),
        ("zstdtar", [".tar.zst", ".tzst"]),
    ]
    for kind, parts in endings:
        for ending in parts:
            if name.endswith(ending):
                return kind
    raise ReadError(f"Unknown archive format '{name}'")


def unpack_archive(
    filename: AnyPath, extract_dir: AnyPath | None = None, format: str | None = None, *, filter: str | None = None
) -> None:
    folder = os.getcwd() if extract_dir is None else fspath(extract_dir)
    name = fspath(filename)
    kind = kind_of_archive(name) if format is None else format
    must_pack(kind, "unpack")
    if kind == "zip":
        if filter is not None:
            raise TypeError("_unpack_zipfile() got an unexpected keyword argument 'filter'")
        if not zipfile.is_zipfile(name):
            raise ReadError(f"{name} is not a zip file")
        with zipfile.ZipFile(name) as whole:
            whole.extractall(folder)
        return
    try:
        tar = tarfile.open(name)
    except tarfile.TarError:
        raise ReadError(f"{name} is not a compressed or uncompressed tar file") from None
    try:
        tar.extractall(folder, filter=filter)
    finally:
        tar.close()


def get_archive_formats() -> list[tuple[str, str]]:
    return [("gztar", "gzip'ed tar-file"), ("tar", "uncompressed tar file"), ("zip", "ZIP file")]


def get_unpack_formats() -> list[tuple[str, list[str], str]]:
    return [
        ("gztar", [".tar.gz", ".tgz"], "gzip'ed tar-file"),
        ("tar", [".tar"], "uncompressed tar file"),
        ("zip", [".zip"], "ZIP file"),
    ]
