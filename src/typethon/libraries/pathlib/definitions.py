from __future__ import annotations

import os
from typing import NewType

from typethon import inout
from typethon.libraries.pathlib.folders.definitions import entries_of
from typethon.libraries.pathlib.patterns.definitions import has_wild, wild
from typethon.libraries.pathlib.texts.definitions import (
    PYTHON,
    base_text,
    child,
    join_all,
    join_text,
    matches,
    matches_whole,
    name_of,
    normal,
    parent_text,
    parent_texts,
    pieces,
    relative_from,
    relative_text,
    root_of,
    stem_of,
    suffix_of,
    suffixes_of,
    uri_of,
    with_name_text,
    with_stem_text,
    with_suffix_text,
)

Path = NewType("Path", str)
PurePath = NewType("PurePath", str)


def Path__make(*parts: str) -> Path:
    return ttw__native_fs_raw(normal(join_all("", parts)))


def Path__divide(p: Path, other: str) -> Path:
    return ttw__native_fs_raw(normal(join_text(str(p), other)))


def Path__joinpath(p: Path, *others: str) -> Path:
    return ttw__native_fs_raw(normal(join_all(str(p), others)))


def Path__name(p: Path) -> str:
    return name_of(str(p))


def Path__suffix(p: Path) -> str:
    return suffix_of(name_of(str(p)))


def Path__suffixes(p: Path) -> list[str]:
    return suffixes_of(name_of(str(p)))


def Path__stem(p: Path) -> str:
    return stem_of(name_of(str(p)))


def Path__parent(p: Path) -> Path:
    return ttw__native_fs_raw(parent_text(str(p)))


def Path__parents(p: Path) -> tuple[Path, ...]:
    return tuple([ttw__native_fs_raw(up) for up in parent_texts(str(p))])


def Path__parts(p: Path) -> tuple[str, ...]:
    return tuple(pieces(str(p)))


def Path__anchor(p: Path) -> str:
    return root_of(str(p))


def Path__drive(p: Path) -> str:
    return ""


def Path__root(p: Path) -> str:
    return root_of(str(p))


def Path__as_posix(p: Path) -> str:
    return str(p)


def Path__is_absolute(p: Path) -> bool:
    return str(p).startswith("/")


def Path__as_uri(p: Path) -> str:
    single, several = "relative path can't be expressed as a file URI", "relative paths can't be expressed as file URIs"
    return uri_of(str(p), several if PYTHON >= 314 else single)


def quiet_kind(path: str, follow: bool) -> int:
    try:
        return ttw__native_fs_kind(path, follow)
    except OSError:
        return 0


def kind_at(path: str, follow: bool) -> int:
    return quiet_kind(path, follow) if PYTHON >= 314 else ttw__native_fs_kind(path, follow)


def Path__exists(p: Path, *, follow_symlinks: bool = True) -> bool:
    return kind_at(str(p), follow_symlinks) != 0


def Path__is_file(p: Path, *, follow_symlinks: bool = True) -> bool:
    return kind_at(str(p), follow_symlinks) == 1


def Path__is_dir(p: Path, *, follow_symlinks: bool = True) -> bool:
    return kind_at(str(p), follow_symlinks) == 2


def Path__is_symlink(p: Path) -> bool:
    return kind_at(str(p), False) == 3


def Path__is_junction(p: Path) -> bool:
    return False


def has_type(path: str, wanted: int) -> bool:
    if kind_at(path, True) != 4:
        return False
    ttw__native_fs_stat(path, True)
    return (ttw__native_fs_stat_part(0) & 0o170000) == wanted


def Path__is_socket(p: Path) -> bool:
    return has_type(str(p), 0o140000)


def Path__is_fifo(p: Path) -> bool:
    return has_type(str(p), 0o010000)


def Path__is_block_device(p: Path) -> bool:
    return has_type(str(p), 0o060000)


def Path__is_char_device(p: Path) -> bool:
    return has_type(str(p), 0o020000)


def Path__is_mount(p: Path) -> bool:
    text = str(p)
    if kind_at(text, PYTHON < 312) != 2:
        return False
    ttw__native_fs_stat(text, True)
    inode, device = ttw__native_fs_stat_part(1), ttw__native_fs_stat_part(2)
    ttw__native_fs_stat(join_text(text, "..") if PYTHON >= 312 else parent_text(text), True)
    return device != ttw__native_fs_stat_part(2) or inode == ttw__native_fs_stat_part(1)


def Path__samefile(p: Path, other: str) -> bool:
    return ttw__native_fs_samefile(str(p), other)


def Path__stat(p: Path, *, follow_symlinks: bool = True) -> _os_stat_result:
    return _os_stat(str(p), follow_symlinks=follow_symlinks)


def Path__lstat(p: Path) -> _os_stat_result:
    return _os_stat(str(p), follow_symlinks=False) if PYTHON < 314 else _os_lstat(str(p))


def account(path: str, follow: bool, group: bool) -> str:
    ttw__native_fs_stat(path, follow)
    number = ttw__native_fs_stat_part(5 if group else 4)
    name = ttw__native_fs_account(number, group)
    if name == "":
        raise KeyError(f"getgrgid(): gid not found: {number}" if group else f"getpwuid(): uid not found: {number}")
    return name


def Path__owner(p: Path, *, follow_symlinks: bool = True) -> str:
    return account(str(p), follow_symlinks, False)


def Path__group(p: Path, *, follow_symlinks: bool = True) -> str:
    return account(str(p), follow_symlinks, True)


def line_ending(newline: str | None) -> str:
    if newline is None or newline == "":
        return "\n"
    if newline != "\n" and newline != "\r" and newline != "\r\n":
        raise ValueError(f"illegal newline value: {newline!r}")
    return newline


def decoded(raw: bytes, errors: str | None) -> str:
    if errors is None or errors == "strict":
        return raw.decode()
    if errors == "ignore":
        return raw.decode(errors="ignore")
    if errors == "replace":
        return raw.decode(errors="replace")
    raise LookupError(f"unknown error handler name '{errors}'")


def plain_newlines(text: str, newline: str | None) -> str:
    line_ending(newline)
    if newline is None and "\r" in text:
        return text.replace("\r\n", "\n").replace("\r", "\n")
    return text


def Path__read_text(p: Path, encoding: str | None = None, errors: str | None = None, newline: str | None = None) -> str:
    return plain_newlines(decoded(ttw__native_fs_read_bytes(str(p)), errors), newline)


def Path__read_text_coded(p: Path, encoding: str | None, errors: str | None = None, newline: str | None = None) -> str:
    raw = ttw__native_fs_read_bytes(str(p))
    name = encoding if encoding is not None else "utf-8"
    if errors == "ignore":
        return plain_newlines(raw.decode(name, errors="ignore"), newline)
    if errors == "replace":
        return plain_newlines(raw.decode(name, errors="replace"), newline)
    return plain_newlines(raw.decode(name), newline)


def ended(data: str, newline: str | None) -> str:
    end = line_ending(newline)
    return data if end == "\n" else data.replace("\n", end)


def Path__write_text(
    p: Path, data: str, encoding: str | None = None, errors: str | None = None, newline: str | None = None
) -> int:
    with open(p, "w") as f:
        f.write(ended(data, newline))
    return len(data)


def Path__write_text_coded(
    p: Path, data: str, encoding: str | None, errors: str | None = None, newline: str | None = None
) -> int:
    name, text = encoding if encoding is not None else "utf-8", ended(data, newline)
    if errors == "ignore":
        ttw__native_fs_write_bytes(str(p), text.encode(name, errors="ignore"))
    elif errors == "replace":
        ttw__native_fs_write_bytes(str(p), text.encode(name, errors="replace"))
    else:
        ttw__native_fs_write_bytes(str(p), text.encode(name))
    return len(data)


def Path__read_bytes(p: Path) -> bytes:
    return ttw__native_fs_read_bytes(str(p))


def Path__write_bytes(p: Path, data: bytes) -> int:
    return ttw__native_fs_write_bytes(str(p), data)


def Path__mkdir(p: Path, mode: int = 511, parents: bool = False, exist_ok: bool = False) -> None:
    text = str(p)
    try:
        ttw__native_fs_mkdir(text, mode)
    except FileNotFoundError:
        if not parents or parent_text(text) == text:
            raise
        Path__mkdir(Path__parent(p), 511, True, True)
        Path__mkdir(p, mode, False, exist_ok)
    except OSError:
        if not exist_ok or not Path__is_dir(p):
            raise


def Path__rmdir(p: Path) -> None:
    ttw__native_fs_rmdir(str(p))


def Path__unlink(p: Path, missing_ok: bool = False) -> None:
    try:
        ttw__native_fs_unlink(str(p))
    except FileNotFoundError:
        if not missing_ok:
            raise


def Path__touch(p: Path, mode: int = 438, exist_ok: bool = True) -> None:
    ttw__native_fs_touch(str(p), exist_ok, mode)


def Path__chmod(p: Path, mode: int, *, follow_symlinks: bool = True) -> None:
    if follow_symlinks:
        ttw__native_fs_chmod(str(p), mode)
    else:
        Path__lchmod(p, mode)


def Path__lchmod(p: Path, mode: int) -> None:
    ttw__native_fs_lchmod(str(p), mode)


def Path__symlink_to(p: Path, target: str, target_is_directory: bool = False) -> None:
    ttw__native_fs_symlink(target, str(p))


def Path__hardlink_to(p: Path, target: str) -> None:
    ttw__native_fs_link(target, str(p))


def Path__readlink(p: Path) -> Path:
    return ttw__native_fs_raw(normal(ttw__native_fs_readlink(str(p))))


def Path__rename(p: Path, target: str) -> Path:
    ttw__native_fs_rename(str(p), target)
    return Path__make(target)


def Path__replace(p: Path, target: str) -> Path:
    ttw__native_fs_replace(str(p), target)
    return Path__make(target)


def quiet_listing(base: str) -> list[str]:
    try:
        return entries_of(base)
    except PermissionError:
        return []


def Path__iterdir(p: Path) -> list[Path]:
    text = str(p)
    out: list[Path] = []
    for name in os.listdir(text) if PYTHON < 313 else entries_of(text):
        out.append(ttw__native_fs_raw(normal(join_text(text, name))))
    return out


def glob_segments(pattern: str) -> list[str]:
    if pattern.startswith("/"):
        raise NotImplementedError("Non-relative patterns are unsupported")
    segs: list[str] = []
    for part in pattern.split("/"):
        if PYTHON < 313 and "**" in part and part != "**":
            raise ValueError("Invalid pattern: '**' can only be an entire path component")
        if part != "" and part != ".":
            segs.append(part)
    if len(segs) == 0:
        raise ValueError(f"Unacceptable pattern: {pattern!r}")
    return segs


def glob_star(base: str, segs: list[str], idx: int, seen: inout[set[tuple[str, int]]], out: inout[list[str]]) -> None:
    if (base, idx) in seen:
        return
    seen.add((base, idx))
    glob_walk(base, segs, idx + 1, seen, out)
    files = PYTHON >= 313 and idx + 1 == len(segs)
    for name in quiet_listing(base):
        sub = child(base, name)
        if quiet_kind(sub, False) == 2:
            glob_walk(sub, segs, idx, seen, out)
        elif files:
            out.append(sub)


def glob_wild(base: str, segs: list[str], idx: int, seen: inout[set[tuple[str, int]]], out: inout[list[str]]) -> None:
    last = idx + 1 == len(segs)
    for name in quiet_listing(base):
        if not wild(name, segs[idx]):
            continue
        sub = child(base, name)
        if last:
            out.append(sub)
        elif quiet_kind(sub, True) == 2:
            glob_walk(sub, segs, idx + 1, seen, out)


def glob_fixed(base: str, segs: list[str], idx: int, seen: inout[set[tuple[str, int]]], out: inout[list[str]]) -> None:
    sub = child(base, segs[idx])
    last = idx + 1 == len(segs)
    found = quiet_kind(sub, not last or PYTHON < 313)
    if last and found != 0:
        out.append(sub)
    elif not last and found == 2:
        glob_walk(sub, segs, idx + 1, seen, out)


def glob_walk(base: str, segs: list[str], idx: int, seen: inout[set[tuple[str, int]]], out: inout[list[str]]) -> None:
    if idx == len(segs):
        out.append(base)
    elif segs[idx] == "**":
        glob_star(base, segs, idx, seen, out)
    elif has_wild(segs[idx]):
        glob_wild(base, segs, idx, seen, out)
    else:
        glob_fixed(base, segs, idx, seen, out)


def Path__glob(p: Path, pattern: str) -> list[Path]:
    segs = glob_segments(pattern)
    base = str(p)
    found: list[str] = []
    seen: set[tuple[str, int]] = set()
    if quiet_kind(base, True) == 2 or (PYTHON >= 313 and "\x00" in base):
        glob_walk(base, segs, 0, seen, found)
    out: list[Path] = []
    dirs_only = pattern.endswith("/")
    for text in found:
        if not dirs_only or quiet_kind(text, True) == 2:
            out.append(ttw__native_fs_raw(text))
    return out


def Path__rglob(p: Path, pattern: str) -> list[Path]:
    return Path__glob(p, "**/" + pattern)


def Path__absolute(p: Path) -> Path:
    text = str(p)
    if text.startswith("/"):
        return p
    return ttw__native_fs_raw(normal(join_text(ttw__native_fs_getcwd(), text)))


class Links:
    def __init__(self) -> None:
        self.found: dict[str, str] = {}
        self.looped: bool = False


def is_link(path: str, strict: bool) -> bool:
    kind = 0
    try:
        kind = ttw__native_fs_kind(path, False)
    except OSError:
        if strict:
            raise
        return False
    if strict and kind == 0:
        ttw__native_fs_size(path)
    return kind == 3


def entered(base: str, name: str, strict: bool, links: inout[Links]) -> str:
    here = join_text(base, name)
    if not is_link(here, strict):
        return here
    if here in links.found:
        known = links.found[here]
        links.looped = known == ""
        return here if known == "" else known
    links.found[here] = ""
    reached = walked(base, ttw__native_fs_readlink(here), strict, links)
    if not links.looped:
        links.found[here] = reached
    return reached


def walked(base: str, rest: str, strict: bool, links: inout[Links]) -> str:
    at = "/" if rest.startswith("/") else base
    for part in rest.split("/"):
        if part == "" or part == ".":
            continue
        if links.looped:
            at = join_text(at, part)
        elif part == "..":
            at = parent_text(at)
        else:
            at = entered(at, part, strict, links)
    return at


def without_parents(text: str) -> str:
    at = "/"
    for part in text.split("/"):
        if part == "..":
            at = parent_text(at)
        elif part != "":
            at = join_text(at, part)
    return at


def loops(path: str) -> bool:
    try:
        ttw__native_fs_size(path)
    except (FileNotFoundError, NotADirectoryError, PermissionError):
        return False
    except OSError:
        return True
    return False


def Path__resolve(p: Path, strict: bool = False) -> Path:
    text = str(p)
    if "\x00" in text:
        ttw__native_fs_stat(text, False)
    links = Links()
    found = walked("/" if text.startswith("/") else ttw__native_fs_getcwd(), text, strict, links)
    if links.looped:
        found = without_parents(found)
        if strict or loops(found):
            raise RuntimeError(f"Symlink loop from {found!r}")
    return ttw__native_fs_raw(found)


def Path__expanduser(p: Path) -> Path:
    text = str(p)
    if not text.startswith("~"):
        return p
    home = ttw__native_fs_expanduser(text)
    if home.startswith("~"):
        raise RuntimeError("Could not determine home directory.")
    return ttw__native_fs_raw(normal(home))


def Path__cwd() -> Path:
    return ttw__native_fs_raw(ttw__native_fs_getcwd())


def Path__home() -> Path:
    return Path__expanduser(ttw__native_fs_raw("~"))


def Path__path_walk_root(p: Path) -> str:
    return str(p)


def Path__path_walk_links(p: Path, dirs: inout[list[str]], files: inout[list[str]]) -> None:
    links = [name for name in dirs if quiet_kind(join_text(str(p), name), False) == 3]
    for name in links:
        dirs.remove(name)
        files.append(name)


def Path__path_walk_item(p: Path, dirs: list[str], files: list[str], follow: bool) -> tuple[Path, list[str], list[str]]:
    folders = dirs[:]
    others = files[:]
    if not follow:
        Path__path_walk_links(p, folders, others)
    return p, folders, others


def Path__with_name(p: Path, name: str) -> Path:
    return ttw__native_fs_raw(with_name_text(str(p), name, "PosixPath"))


def Path__with_stem(p: Path, stem: str) -> Path:
    return ttw__native_fs_raw(with_stem_text(str(p), stem, "PosixPath"))


def Path__with_suffix(p: Path, suffix: str) -> Path:
    return ttw__native_fs_raw(with_suffix_text(str(p), suffix, "PosixPath"))


def Path__relative_to(p: Path, other: str, *others: str, walk_up: bool = False) -> Path:
    return ttw__native_fs_raw(relative_from(str(p), base_text("relative_to", other, others), walk_up))


def Path__is_relative_to(p: Path, other: str, *others: str) -> bool:
    return relative_text(str(p), base_text("is_relative_to", other, others)) is not None


def Path__match(p: Path, pattern: str) -> bool:
    return matches(str(p), pattern)


def Path__full_match(p: Path, pattern: str) -> bool:
    return matches_whole(str(p), pattern)


def PurePath__make(*parts: str) -> PurePath:
    return ttw__native_pure_raw(normal(join_all("", parts)))


def PurePath__divide(p: PurePath, other: str) -> PurePath:
    return ttw__native_pure_raw(normal(join_text(str(p), other)))


def PurePath__joinpath(p: PurePath, *others: str) -> PurePath:
    return ttw__native_pure_raw(normal(join_all(str(p), others)))


def PurePath__name(p: PurePath) -> str:
    return name_of(str(p))


def PurePath__suffix(p: PurePath) -> str:
    return suffix_of(name_of(str(p)))


def PurePath__suffixes(p: PurePath) -> list[str]:
    return suffixes_of(name_of(str(p)))


def PurePath__stem(p: PurePath) -> str:
    return stem_of(name_of(str(p)))


def PurePath__parent(p: PurePath) -> PurePath:
    return ttw__native_pure_raw(parent_text(str(p)))


def PurePath__parents(p: PurePath) -> tuple[PurePath, ...]:
    return tuple([ttw__native_pure_raw(up) for up in parent_texts(str(p))])


def PurePath__parts(p: PurePath) -> tuple[str, ...]:
    return tuple(pieces(str(p)))


def PurePath__anchor(p: PurePath) -> str:
    return root_of(str(p))


def PurePath__drive(p: PurePath) -> str:
    return ""


def PurePath__root(p: PurePath) -> str:
    return root_of(str(p))


def PurePath__as_posix(p: PurePath) -> str:
    return str(p)


def PurePath__is_absolute(p: PurePath) -> bool:
    return str(p).startswith("/")


def PurePath__as_uri(p: PurePath) -> str:
    return uri_of(str(p), "relative path can't be expressed as a file URI")


def PurePath__with_name(p: PurePath, name: str) -> PurePath:
    return ttw__native_pure_raw(with_name_text(str(p), name, "PurePosixPath"))


def PurePath__with_stem(p: PurePath, stem: str) -> PurePath:
    return ttw__native_pure_raw(with_stem_text(str(p), stem, "PurePosixPath"))


def PurePath__with_suffix(p: PurePath, suffix: str) -> PurePath:
    return ttw__native_pure_raw(with_suffix_text(str(p), suffix, "PurePosixPath"))


def PurePath__relative_to(p: PurePath, other: str, *others: str, walk_up: bool = False) -> PurePath:
    return ttw__native_pure_raw(relative_from(str(p), base_text("relative_to", other, others), walk_up))


def PurePath__is_relative_to(p: PurePath, other: str, *others: str) -> bool:
    return relative_text(str(p), base_text("is_relative_to", other, others)) is not None


def PurePath__match(p: PurePath, pattern: str) -> bool:
    return matches(str(p), pattern)


def PurePath__full_match(p: PurePath, pattern: str) -> bool:
    return matches_whole(str(p), pattern)


__all__ = ["Path", "Path__cwd", "Path__home", "PurePath"]
