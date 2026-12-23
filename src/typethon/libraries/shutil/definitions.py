from __future__ import annotations


class Error(OSError):
    pass


class SameFileError(Error):
    pass


def basename(path: str) -> str:
    return path.rstrip("/").rpartition("/")[2]


def inside(src: str, dst: str) -> str:
    if ttw__native_fs_kind(dst, True) != 2:
        return dst
    return dst.rstrip("/") + "/" + basename(src)


def copyfile(src: str, dst: str) -> str:
    if ttw__native_fs_same(src, dst):
        raise SameFileError(f"{src!r} and {dst!r} are the same file")
    ttw__native_fs_copyfile(src, dst)
    return dst


def copymode(src: str, dst: str) -> None:
    ttw__native_fs_copymode(src, dst)


def copystat(src: str, dst: str) -> None:
    ttw__native_fs_copystat(src, dst)


def copy(src: str, dst: str) -> str:
    target = inside(src, dst)
    copyfile(src, target)
    ttw__native_fs_copymode(src, target)
    return target


def copy2(src: str, dst: str) -> str:
    target = inside(src, dst)
    copyfile(src, target)
    ttw__native_fs_copystat(src, target)
    return target


def copytree(src: str, dst: str, dirs_exist_ok: bool = False) -> str:
    ttw__native_fs_copytree(src, dst, dirs_exist_ok)
    return dst


def rmtree(path: str, ignore_errors: bool = False) -> None:
    ttw__native_fs_rmtree(path, ignore_errors)


def folders_of(path: str) -> str:
    parts: list[str] = []
    for part in (path if path.startswith("/") else ttw__native_fs_getcwd() + "/" + path).split("/"):
        if part == "..":
            if len(parts) > 0:
                parts.pop()
        elif part != "" and part != ".":
            parts.append(part + "/")
    return "/" + "".join(parts)


def copied_away(src: str, dst: str, target: str) -> None:
    kind = ttw__native_fs_kind(src, False)
    if kind == 3:
        ttw__native_fs_symlink(ttw__native_fs_readlink(src), target)
        ttw__native_fs_unlink(src)
    elif kind == 2:
        if folders_of(dst).startswith(folders_of(src)):
            raise Error(f"Cannot move a directory '{src}' into itself '{dst}'.")
        ttw__native_fs_copytree(src, target, False)
        ttw__native_fs_rmtree(src, False)
    else:
        copy2(src, target)
        ttw__native_fs_unlink(src)


def move(src: str, dst: str) -> str:
    if ttw__native_fs_kind(dst, True) == 2 and ttw__native_fs_same(src, dst) and ttw__native_fs_kind(src, False) != 3:
        ttw__native_fs_rename(src, dst)
        return dst
    target = inside(src, dst)
    if target != dst and ttw__native_fs_kind(target, True) != 0:
        raise Error(f"Destination path '{target}' already exists")
    try:
        ttw__native_fs_rename(src, target)
    except OSError:
        copied_away(src, dst, target)
    return target


def which(cmd: str) -> str | None:
    if "/" in cmd:
        return cmd if ttw__native_fs_kind(cmd, True) == 1 and ttw__native_fs_executable(cmd) else None
    path = ttw__native_fs_env("PATH")
    for folder in (path if path != "" else "/bin:/usr/bin").split(":"):
        found = folder.rstrip("/") + "/" + cmd
        if folder != "" and ttw__native_fs_kind(found, True) == 1 and ttw__native_fs_executable(found):
            return found
    return None


__all__ = [
    "Error",
    "SameFileError",
    "copy",
    "copy2",
    "copyfile",
    "copymode",
    "copystat",
    "copytree",
    "move",
    "rmtree",
    "which",
]
