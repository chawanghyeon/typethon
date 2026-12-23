from __future__ import annotations


class Error(OSError):
    pass


class SameFileError(Error):
    pass


def basename(path: str) -> str:
    return path.rstrip("/").rpartition("/")[2]


def inside(src: str, dst: str) -> str:
    if ttfs__kind(dst, True) != 2:
        return dst
    return dst.rstrip("/") + "/" + basename(src)


def copyfile(src: str, dst: str) -> str:
    if ttfs__same(src, dst):
        raise SameFileError(f"{src!r} and {dst!r} are the same file")
    ttfs__copyfile(src, dst)
    return dst


def copymode(src: str, dst: str) -> None:
    ttfs__copymode(src, dst)


def copystat(src: str, dst: str) -> None:
    ttfs__copystat(src, dst)


def copy(src: str, dst: str) -> str:
    target = inside(src, dst)
    copyfile(src, target)
    ttfs__copymode(src, target)
    return target


def copy2(src: str, dst: str) -> str:
    target = inside(src, dst)
    copyfile(src, target)
    ttfs__copystat(src, target)
    return target


def copytree(src: str, dst: str, dirs_exist_ok: bool = False) -> str:
    ttfs__copytree(src, dst, dirs_exist_ok)
    return dst


def rmtree(path: str, ignore_errors: bool = False) -> None:
    ttfs__rmtree(path, ignore_errors)


def folders_of(path: str) -> str:
    parts: list[str] = []
    for part in (path if path.startswith("/") else ttfs__getcwd() + "/" + path).split("/"):
        if part == "..":
            if len(parts) > 0:
                parts.pop()
        elif part != "" and part != ".":
            parts.append(part + "/")
    return "/" + "".join(parts)


def copied_away(src: str, dst: str, target: str) -> None:
    kind = ttfs__kind(src, False)
    if kind == 3:
        ttfs__symlink(ttfs__readlink(src), target)
        ttfs__unlink(src)
    elif kind == 2:
        if folders_of(dst).startswith(folders_of(src)):
            raise Error(f"Cannot move a directory '{src}' into itself '{dst}'.")
        ttfs__copytree(src, target, False)
        ttfs__rmtree(src, False)
    else:
        copy2(src, target)
        ttfs__unlink(src)


def move(src: str, dst: str) -> str:
    if ttfs__kind(dst, True) == 2 and ttfs__same(src, dst) and ttfs__kind(src, False) != 3:
        ttfs__rename(src, dst)
        return dst
    target = inside(src, dst)
    if target != dst and ttfs__kind(target, True) != 0:
        raise Error(f"Destination path '{target}' already exists")
    try:
        ttfs__rename(src, target)
    except OSError:
        copied_away(src, dst, target)
    return target


def which(cmd: str) -> str | None:
    if "/" in cmd:
        return cmd if ttfs__kind(cmd, True) == 1 and ttfs__executable(cmd) else None
    path = ttfs__env("PATH")
    for folder in (path if path != "" else "/bin:/usr/bin").split(":"):
        found = folder.rstrip("/") + "/" + cmd
        if folder != "" and ttfs__kind(found, True) == 1 and ttfs__executable(found):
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
