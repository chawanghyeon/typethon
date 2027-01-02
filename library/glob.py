import os
from collections.abc import Iterator

from _patterns import fits, has_magic
from _system import FOLDER, is_kind

__all__ = ["escape", "glob", "has_magic", "iglob"]
__lacks__ = {
    "glob0": "CPython removes it in 3.15: write `glob` with `root_dir`",
    "glob1": "CPython removes it in 3.15: write `glob` with `root_dir`",
    "translate": "write `glob` to find files or `PurePath.full_match` to test a path",
}

ANY_DEPTH = "**"


class Way:
    def __init__(self, root: str, is_recursive: bool, shows_hidden: bool) -> None:
        self.root: str = root
        self.is_recursive: bool = is_recursive
        self.shows_hidden: bool = shows_hidden


def below(folder: str, name: str) -> str:
    if folder == "" or name == "":
        return folder + name
    return os.path.join(folder, name)


def names_in(folder: str, only_folders: bool) -> list[str]:
    try:
        names = os.listdir("." if folder == "" else folder)
    except OSError:
        return []
    return [name for name in names if not only_folders or is_kind(below(folder, name), FOLDER, True)]


def matches(way: Way, folder: str, pattern: str, only_folders: bool) -> Iterator[str]:
    shows = way.shows_hidden or pattern.startswith(".")
    for name in names_in(folder, only_folders):
        if (shows or not name.startswith(".")) and fits(name, pattern):
            yield name


def all_below(way: Way, folder: str, only_folders: bool) -> Iterator[str]:
    for name in names_in(folder, only_folders):
        if way.shows_hidden or not name.startswith("."):
            yield name
            for inner in all_below(way, below(folder, name), only_folders):
                yield below(name, inner)


def named(way: Way, folder: str, pattern: str, only_folders: bool) -> Iterator[str]:
    if way.is_recursive and pattern == ANY_DEPTH:
        if folder == "" or os.path.isdir(folder):
            yield ""
        for name in all_below(way, folder, only_folders):
            yield name
    elif has_magic(pattern):
        for name in matches(way, folder, pattern, only_folders):
            yield name
    elif os.path.isdir(folder) if pattern == "" else os.path.lexists(below(folder, pattern)):
        yield pattern


def found(way: Way, path: str, only_folders: bool) -> Iterator[str]:
    folder, pattern = os.path.split(path)
    if not has_magic(path):
        if os.path.isdir(below(way.root, folder)) if pattern == "" else os.path.lexists(below(way.root, path)):
            yield path
    elif folder == "":
        for name in named(way, way.root, pattern, only_folders):
            yield name
    elif folder != path and has_magic(folder):
        for outer in found(way, folder, True):
            for name in named(way, below(way.root, outer), pattern, only_folders):
                yield os.path.join(outer, name)
    else:
        for name in named(way, below(way.root, folder), pattern, only_folders):
            yield os.path.join(folder, name)


def iglob(
    pathname: str,
    *,
    root_dir: AnyPath | None = None,
    recursive: bool = False,
    include_hidden: bool = False,
) -> Iterator[str]:
    way = Way("" if root_dir is None else fspath(root_dir), recursive, include_hidden)
    skips = pathname == "" or recursive and pathname.startswith(ANY_DEPTH)
    for path in found(way, pathname, False):
        if not skips or path != "":
            yield path
        skips = False


def glob(
    pathname: str,
    *,
    root_dir: AnyPath | None = None,
    recursive: bool = False,
    include_hidden: bool = False,
) -> list[str]:
    return list(iglob(pathname, root_dir=root_dir, recursive=recursive, include_hidden=include_hidden))


def escape(pathname: str) -> str:
    return "".join([f"[{letter}]" if letter in "*?[" else letter for letter in pathname])
