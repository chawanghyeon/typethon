from __future__ import annotations

from typethon import inout
from typethon.libraries.pathlib.folders.definitions import entries_of
from typethon.libraries.pathlib.patterns.definitions import matched, tokens_of


class Options:
    def __init__(self, root: str, recursive: bool, hidden: bool) -> None:
        self.root: str = root
        self.recursive: bool = recursive
        self.hidden: bool = hidden


def has_magic(s: str) -> bool:
    return "*" in s or "?" in s or "[" in s


def is_hidden(name: str) -> bool:
    return name.startswith(".")


def path_join(a: str, b: str) -> str:
    if b.startswith("/") or a == "":
        return b
    if a.endswith("/"):
        return a + b
    return a + "/" + b


def join(a: str, b: str) -> str:
    if a == "" or b == "":
        return a if a != "" else b
    return path_join(a, b)


def dirname_of(p: str) -> str:
    head = p[: p.rfind("/") + 1]
    if head != "" and head != "/" * len(head):
        return head.rstrip("/")
    return head


def basename_of(p: str) -> str:
    return p[p.rfind("/") + 1 :]


def lexists(path: str) -> bool:
    try:
        return ttw__native_fs_kind(path, False) != 0
    except OSError:
        return False


def isdir(path: str) -> bool:
    try:
        return ttw__native_fs_kind(path, True) == 2
    except OSError:
        return False


def scanned(directory: str) -> list[str]:
    try:
        return entries_of(directory if directory != "" else ".")
    except OSError:
        return []


def listing(directory: str, dironly: bool) -> list[str]:
    names = scanned(directory)
    if not dironly:
        return names
    return [name for name in names if isdir(join(directory, name))]


def matching(o: Options, directory: str, pattern: str, dironly: bool) -> list[str]:
    names = listing(directory, dironly)
    if not (o.hidden or is_hidden(pattern)):
        names = [name for name in names if not is_hidden(name)]
    tokens = tokens_of(pattern)
    return [name for name in names if matched(tokens, name)]


def fixed(directory: str, basename: str) -> list[str]:
    if basename != "":
        return [basename] if lexists(join(directory, basename)) else []
    return [basename] if isdir(directory) else []


def below(o: Options, directory: str, dironly: bool, out: inout[list[str]]) -> None:
    for x in listing(directory, dironly):
        if o.hidden or not is_hidden(x):
            out.append(x)
            sub: list[str] = []
            below(o, join(directory, x) if directory != "" else x, dironly, sub)
            for y in sub:
                out.append(join(x, y))


def everything(o: Options, directory: str, dironly: bool) -> list[str]:
    out: list[str] = [""] if directory == "" or isdir(directory) else []
    below(o, directory, dironly, out)
    return out


def names_in(o: Options, directory: str, basename: str, dironly: bool) -> list[str]:
    if not has_magic(basename):
        return fixed(directory, basename)
    if o.recursive and basename == "**":
        return everything(o, directory, dironly)
    return matching(o, directory, basename, dironly)


def walk(o: Options, pathname: str, dironly: bool, out: inout[list[str]]) -> None:
    dirname = dirname_of(pathname)
    basename = basename_of(pathname)
    if not has_magic(pathname):
        found = fixed(join(o.root, dirname), "") if basename == "" else fixed(o.root, pathname)
        if len(found) > 0:
            out.append(pathname)
        return
    if dirname == "":
        out.extend(names_in(o, o.root, basename, dironly))
        return
    dirs: list[str] = []
    if dirname != pathname and has_magic(dirname):
        walk(o, dirname, True, dirs)
    else:
        dirs.append(dirname)
    for d in dirs:
        for name in names_in(o, join(o.root, d), basename, dironly):
            out.append(path_join(d, name))


def glob(
    pathname: str, root_dir: str | None = None, recursive: bool = False, include_hidden: bool = False
) -> list[str]:
    root = ""
    if root_dir is not None:
        root = root_dir
    out: list[str] = []
    walk(Options(root, recursive, include_hidden), pathname, False, out)
    if (pathname == "" or (recursive and pathname[:2] == "**")) and len(out) > 0 and out[0] == "":
        return out[1:]
    return out


def iglob(
    pathname: str, root_dir: str | None = None, recursive: bool = False, include_hidden: bool = False
) -> list[str]:
    return glob(pathname, root_dir, recursive, include_hidden)


def escape(pathname: str) -> str:
    out: list[str] = []
    for c in pathname:
        out.append("[" + c + "]" if c == "*" or c == "?" or c == "[" else c)
    return "".join(out)


__all__ = ["escape", "glob", "has_magic", "iglob"]
