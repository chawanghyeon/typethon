import os
from collections.abc import Callable, Iterator
from typing import Self

from _patterns import fits, fits_path, has_magic
from _system import FOLDER, is_kind, list_folder
from _walk import Walk
from typethon import borrow, inout, own

__all__ = ["Path", "PosixPath", "PurePath", "PurePosixPath"]
__lacks__ = {
    "UnsupportedOperation": "nothing raises it on macOS and Linux, so leave the handler out",
    "PureWindowsPath": "typethon runs on macOS and Linux, and has the paths of those systems only",
    "WindowsPath": "typethon runs on macOS and Linux, and has the paths of those systems only",
}

EXISTS = 1
STEP = 2


def owner_name(number: int, is_group: bool) -> str: ...


def root_size(text: str) -> int:
    if not text.startswith("/"):
        return 0
    return 2 if text.startswith("//") and not text.startswith("///") else 1


def normal(text: str) -> str:
    if text and "//" not in text and "/." not in text and text[-1] != "/" and not text.startswith("./"):
        return text
    size = root_size(text)
    parts = [part for part in text[size:].split("/") if part not in ("", ".")]
    whole = text[:size] + "/".join(parts)
    return whole if whole else "."


def python_class(name: str) -> PackageObject:
    return package_part("pathlib", "pathlib", name)


def joined(lead: str, parts: tuple[AnyPath, ...]) -> str:
    whole = lead
    for part in parts:
        text = fspath(part)
        whole = text if text.startswith("/") or not whole else f"{whole}/{text}"
    return normal(whole)


def tail_of(text: str) -> list[str]:
    rest = "" if text == "." else text[root_size(text) :]
    return rest.split("/") if rest else []


def parts_of(text: str) -> list[str]:
    root = text[: root_size(text)]
    return [root, *tail_of(text)] if root else tail_of(text)


def above(text: str) -> str:
    size = root_size(text)
    at = max(text.rfind("/"), size)
    return text[:at] if at > 0 else "."


def name_of(text: str) -> str:
    return "" if text == "." else text[max(text.rfind("/") + 1, root_size(text)) :]


def suffix_start(name: str) -> int:
    at = name.rfind(".")
    return at if at > 0 and name[:at].strip(".") else len(name)


def fits_cased(name: str, pattern: str, is_cased: bool) -> bool:
    return fits(name, pattern) if is_cased else fits(name.lower(), pattern.lower())


def quoted(text: str) -> str:
    out = TextMaker()
    for letter in text:
        if letter.isascii() and (letter.isalnum() or letter in "_.-~/"):
            out.add(letter)
        else:
            out.add("".join([f"%{byte:02X}" for byte in letter.encode()]))
    return out.whole()


def pattern_parts(pattern: str) -> list[str]:
    if pattern.startswith("/"):
        raise NotImplementedError("Non-relative patterns are unsupported")
    parts = [part for part in pattern.split("/") if part not in ("", ".")]
    if not parts:
        raise ValueError(f"Unacceptable pattern: {pattern!r}")
    if pattern.endswith("/"):
        parts.append("")
    return parts


class Search:
    def __init__(self, root: str, parts: own[list[str]], is_cased: bool, is_exact: bool, follows: bool) -> None:
        lead = root if root.endswith("/") else f"{root}/"
        self.root: int = root_size(root)
        self.parts: list[str] = parts
        self.is_cased: bool = is_cased
        self.is_exact: bool = is_exact
        self.follows: bool = follows
        self.cut: int = 2 if root == "." else 0
        self.left: list[tuple[str, int, int, int]] = [(lead, 0, 0, 0)]

    def __iter__(self) -> Self:
        return self

    def __next__(self: inout[Self]) -> str:
        while self.left:
            text, at, how, base = self.left.pop()
            if at == len(self.parts):
                if how == EXISTS or is_kind(text, 0, False):
                    return self.shown(text)
            elif self.parts[at] == "**":
                self.enter(text, at, how, base)
            elif self.parts[at] in ("", ".."):
                self.left.append((self.joined(text, at), at + 1, how, 0))
            elif not self.is_exact and not has_magic(self.parts[at]):
                self.left.append((self.joined(text, at), at + 1, 0, 0))
            else:
                self.look(text, at)
        raise StopIteration

    def joined(self, text: str, at: int) -> str:
        whole = text + self.parts[at]
        return f"{whole}/" if at + 1 < len(self.parts) else whole

    def shown(self, text: str) -> str:
        found = text[self.cut :]
        return found[:-1] if len(found) > max(self.root, 1) and found.endswith("/") else found

    def entries(self, text: str) -> list[str]:
        try:
            return list_folder(text, "scandir")
        except OSError:
            return []

    def is_folder(self, text: str, entry: str, follows: bool) -> bool:
        is_unsure = entry[0] == "?" or (follows and entry[0] == "l")
        return is_kind(text + entry[1:], FOLDER, follows) if is_unsure else entry[0] == "d"

    def look(self: inout[Self], text: str, at: int) -> None:
        pattern = self.parts[at]
        has_more = at + 1 < len(self.parts)
        found = self.entries(text)
        found.reverse()
        for entry in found:
            name = entry[1:]
            if not fits_cased(name, pattern, self.is_cased):
                continue
            if not has_more:
                self.left.append((text + name, at + 1, EXISTS, 0))
            elif self.is_folder(text, entry, True):
                self.left.append((f"{text}{name}/", at + 1, EXISTS, 0))

    def enter(self: inout[Self], text: str, at: int, how: int, base: int) -> None:
        after = at + 1
        while after < len(self.parts) and self.parts[after] == "**":
            after += 1
        while self.follows and after < len(self.parts) and self.parts[after] not in ("", ".."):
            after += 1
        pattern = "/".join(self.parts[at:after]) if self.follows else "**"
        if how != STEP:
            self.left.append((text, at, STEP, len(text)))
            if self.reaches("", pattern):
                self.left.append((text, after, how, 0))
            return
        has_more = after < len(self.parts)
        met: list[tuple[str, int, int, int]] = []
        for entry in self.entries(text):
            whole = text + entry[1:]
            is_folder = self.is_folder(text, entry, self.follows)
            if is_folder:
                self.left.append((f"{whole}/", at, STEP, base))
            if (is_folder or not has_more) and self.reaches(whole[base:], pattern):
                met.append((f"{whole}/" if has_more else whole, after, EXISTS, 0))
        met.reverse()
        self.left.extend(met)

    def reaches(self, rest: str, pattern: str) -> bool:
        if pattern == "**":
            return True
        return fits_path(rest, pattern, True) if self.is_cased else fits_path(rest.lower(), pattern.lower(), True)


class PathParents[P](SequenceParts[P]):
    def __init__(self, above: own[list[P]], shown: str) -> None:
        self.above: list[P] = above
        self.label: str = shown

    def __len__(self) -> int:
        return len(self.above)

    def __getitem__(self, index: int) -> P:
        if index >= len(self.above) or index < -len(self.above):
            raise IndexError(index)
        return self.above[index]

    def __slice__(self, start: int | None, stop: int | None, step: int | None) -> tuple[P, ...]:
        return tuple(self.above[start:stop:step])

    def __iter__(self) -> Iterator[P]:
        for one in self.above:
            yield one

    def __repr__(self) -> str:
        return f"<{self.label}.parents>"


class PathParts:
    def __init__(self, *args: AnyPath) -> None:
        self.text: str = joined("", args)

    @classmethod
    def _of(cls, text: str) -> Self:
        made = cls()
        made.text = text
        return made

    def with_segments(self, *pathsegments: AnyPath) -> Self:
        return self._of(joined("", pathsegments))

    def joinpath(self, *pathsegments: AnyPath) -> Self:
        return self._of(joined(self.text, pathsegments))

    def __truediv__(self, key: AnyPath) -> Self:
        return self._of(normal(os.path.join(self.text, key)))

    def __rtruediv__(self, key: AnyPath) -> Self:
        return self._of(normal(os.path.join(key, self.text)))

    def __fspath__(self) -> str:
        return self.text

    def __str__(self) -> str:
        return self.text

    def __repr__(self) -> str:
        return f"{raw_name(self)}({self.text!r})"

    def __hash__(self) -> int:
        return hash(self.text)

    def __eq__(self, other: Self) -> bool:
        return self.text == other.text

    def __lt__(self, other: Self) -> bool:
        return self.text.replace("/", "\0") < other.text.replace("/", "\0")

    def __le__(self, other: Self) -> bool:
        return self.text.replace("/", "\0") <= other.text.replace("/", "\0")

    def as_posix(self) -> str:
        return self.text

    @property
    def drive(self) -> str:
        return ""

    @property
    def root(self) -> str:
        return self.text[: root_size(self.text)]

    @property
    def anchor(self) -> str:
        return self.text[: root_size(self.text)]

    @property
    def parts(self) -> tuple[str, ...]:
        return tuple(parts_of(self.text))

    @property
    def parent(self) -> Self:
        return self._of(above(self.text))

    @property
    def parents(self) -> PathParents[Self]:
        found: list[Self] = []
        text = self.text
        while above(text) != text:
            text = above(text)
            found.append(self._of(text))
        return PathParents(found, raw_name(self))

    @property
    def name(self) -> str:
        return name_of(self.text)

    @property
    def stem(self) -> str:
        name = name_of(self.text)
        return name[: suffix_start(name)]

    @property
    def suffix(self) -> str:
        name = name_of(self.text).lstrip(".")
        at = name.rfind(".")
        return name[at:] if at >= 0 else ""

    @property
    def suffixes(self) -> list[str]:
        return [f".{part}" for part in name_of(self.text).lstrip(".").split(".")[1:]]

    def with_name(self, name: str) -> Self:
        if name in ("", ".") or "/" in name:
            raise ValueError(f"Invalid name {name!r}")
        size = len(name_of(self.text))
        if size == 0:
            raise ValueError(f"{self!r} has an empty name")
        return self._of(self.text[: len(self.text) - size] + name)

    def with_stem(self, stem: str) -> Self:
        suffix = self.suffix
        if suffix and not stem:
            raise ValueError(f"{self!r} has a non-empty suffix")
        return self.with_name(stem + suffix)

    def with_suffix(self, suffix: str) -> Self:
        stem = self.stem
        if not stem:
            raise ValueError(f"{self!r} has an empty name")
        if suffix and not suffix.startswith("."):
            raise ValueError(f"Invalid suffix {suffix!r}")
        return self.with_name(stem + suffix)

    def relative_to(self, other: AnyPath, *, walk_up: bool = False) -> Self:
        given = normal(fspath(other))
        own, base = parts_of(self.text), parts_of(given)
        steps = 0
        while own[: len(base)] != base:
            if not walk_up:
                raise ValueError(f"{self.text!r} is not in the subpath of {given!r}")
            if base == [".."] or base[-1] == "..":
                raise ValueError(f"'..' segment in {given!r} cannot be walked")
            if len(base) == 1 and base[0].startswith("/"):
                raise ValueError(f"{self.text!r} and {given!r} have different anchors")
            base.pop()
            steps += 1
        if not base and root_size(self.text) != root_size(given):
            raise ValueError(
                f"{self.text!r} and {given!r} have different anchors"
                if walk_up
                else f"{self.text!r} is not in the subpath of {given!r}"
            )
        rest = "/".join([".."] * steps + own[len(base) :])
        return self._of(rest if rest else ".")

    def is_relative_to(self, other: AnyPath) -> bool:
        given = normal(fspath(other))
        base = parts_of(given)
        is_near = root_size(self.text) == root_size(given)
        return is_near and parts_of(self.text)[: len(base)] == base

    def is_absolute(self) -> bool:
        return self.text.startswith("/")

    def is_reserved(self) -> bool:
        return False

    def as_uri(self) -> str:
        if not self.text.startswith("/"):
            raise ValueError("relative paths can't be expressed as file URIs")
        return f"file://{quoted(self.text)}"

    def full_match(self, pattern: AnyPath, *, case_sensitive: bool | None = None) -> bool:
        wanted = normal(fspath(pattern))
        own = "" if self.text == "." else self.text
        whole = "" if wanted == "." else wanted
        if case_sensitive is False:
            return fits_path(own.lower(), whole.lower(), True)
        return fits_path(own, whole, True)

    def match(self, path_pattern: AnyPath, *, case_sensitive: bool | None = None) -> bool:
        wanted = normal(fspath(path_pattern))
        own, patterns = parts_of(self.text), parts_of(wanted)
        if not patterns:
            raise ValueError("empty pattern")
        spare = len(own) - len(patterns)
        if spare < 0 or (spare > 0 and root_size(wanted) > 0):
            return False
        if case_sensitive is False:
            return all([fits_path(name.lower(), one.lower(), False) for name, one in zip(own[spare:], patterns)])
        return all([fits_path(name, one, False) for name, one in zip(own[spare:], patterns)])


@handle
@named("PurePosixPath")
class PurePath(PathParts):
    @inner
    def sent_out(self) -> PackageObject:
        return package_call(python_class("PurePath"), [package_of_str(self.text)], "")

    @inner
    @staticmethod
    def is_outside(of: PackageObject) -> bool:
        return package_is_a(of, python_class("PurePath")) and not package_is_a(of, python_class("Path"))

    @inner
    @staticmethod
    def read_in(of: PackageObject, wanted: str) -> PurePath:
        if not PurePath.is_outside(of):
            not_expected(of, wanted)
        return PurePath(str(of))


def given[T](value: own[T]) -> T:
    return value


class PathWalk:
    def __init__(self, inner: own[Walk], cut: int) -> None:
        self.inner: Walk = inner
        self.cut: int = cut
        self.base: str = ""
        self.row: tuple[Path, list[str], list[str]] = (Path(), [], [])

    def next_spot(self: inout[Self], at: int) -> int:
        fresh: tuple[Path, list[str], list[str]] = (Path(), [], [])
        row, self.row = self.row, fresh
        _, folders, others = given(row)
        self.inner.row = (self.base, folders, others)
        if self.inner.next_spot(0) < 0:
            return -1
        empty: tuple[str, list[str], list[str]] = ("", [], [])
        found, self.inner.row = self.inner.row, empty
        base, folders, others = given(found)
        self.base = base
        self.row = (Path(base[self.cut :]), folders, others)
        return 0

    def at_spot(self, at: int) -> borrow[tuple[Path, list[str], list[str]]]:
        return self.row

    def __iter__(self) -> Self:
        return self

    def __next__(self: inout[Self]) -> borrow[tuple[Path, list[str], list[str]]]:
        if self.next_spot(0) < 0:
            raise StopIteration
        return self.row


class FoundPaths:
    def __init__(self, search: own[Search]) -> None:
        self.search: Search = search

    def __iter__(self) -> Self:
        return self

    def __next__(self: inout[Self]) -> Path:
        return Path(self.search.__next__())


class FolderPaths:
    def __init__(self, left: own[list[str]], lead: str) -> None:
        self.left: list[str] = left
        self.lead: str = lead

    def __iter__(self) -> Self:
        return self

    def __next__(self: inout[Self]) -> Path:
        if not self.left:
            raise StopIteration
        return Path(self.lead + self.left.pop()[1:])


@handle
@named("PosixPath")
class Path(PathParts):
    @inner
    def sent_out(self) -> PackageObject:
        return package_call(python_class("Path"), [package_of_str(self.text)], "")

    @inner
    @staticmethod
    def is_outside(of: PackageObject) -> bool:
        return package_is_a(of, python_class("Path"))

    @inner
    @staticmethod
    def read_in(of: PackageObject, wanted: str) -> Path:
        if not Path.is_outside(of):
            not_expected(of, wanted)
        return Path(str(of))

    @classmethod
    def cwd(cls) -> Path:
        return Path(os.getcwd())

    @classmethod
    def home(cls) -> Path:
        found = os.path.expanduser("~")
        if found == "~":
            raise RuntimeError("Could not determine home directory.")
        return Path(found)

    def stat(self, *, follow_symlinks: bool = True) -> os.stat_result:
        return os.stat(self, follow_symlinks=follow_symlinks)

    def lstat(self) -> os.stat_result:
        return os.lstat(self)

    def exists(self, *, follow_symlinks: bool = True) -> bool:
        return is_kind(self, 0, follow_symlinks)

    def is_file(self, *, follow_symlinks: bool = True) -> bool:
        return is_kind(self, 0o100000, follow_symlinks)

    def is_dir(self, *, follow_symlinks: bool = True) -> bool:
        return is_kind(self, 0o040000, follow_symlinks)

    def is_symlink(self) -> bool:
        return is_kind(self, 0o120000, False)

    def is_junction(self) -> bool:
        return False

    def is_mount(self) -> bool:
        return os.path.ismount(self)

    def is_block_device(self) -> bool:
        return is_kind(self, 0o060000, True)

    def is_char_device(self) -> bool:
        return is_kind(self, 0o020000, True)

    def is_fifo(self) -> bool:
        return is_kind(self, 0o010000, True)

    def is_socket(self) -> bool:
        return is_kind(self, 0o140000, True)

    def samefile(self, other_path: AnyPath) -> bool:
        return os.path.samefile(self, other_path)

    def open(
        self,
        mode: str = "r",
        buffering: int = -1,
        encoding: str | None = None,
        errors: str | None = None,
        newline: str | None = None,
    ) -> TextIO:
        return open(self, mode, buffering, encoding, errors, newline)

    def open__bytes(self, mode: str, buffering: int = -1) -> BinaryIO:
        return open__bytes(self, mode, buffering)

    def read_text(
        self, encoding: str | None = None, errors: str | None = None, newline: str | None = None
    ) -> str:
        with open(self, "r", -1, encoding, errors, newline) as file:
            return file.read()

    def read_bytes(self) -> bytes:
        with open(self, "rb") as file:
            return file.read()

    def write_text(
        self,
        data: str,
        encoding: str | None = None,
        errors: str | None = None,
        newline: str | None = None,
    ) -> int:
        with open(self, "w", -1, encoding, errors, newline) as file:
            return file.write(data)

    def write_bytes(self, data: bytes | bytearray) -> int:
        with open(self, "wb") as file:
            return file.write(data)

    def iterdir(self) -> FolderPaths:
        text = str(self)
        found = list_folder(text, "scandir")
        found.reverse()
        return FolderPaths(found, "" if text == "." else text if text.endswith("/") else f"{text}/")

    def glob(
        self, pattern: AnyPath, *, case_sensitive: bool | None = None, recurse_symlinks: bool = False
    ) -> FoundPaths:
        parts = pattern_parts(fspath(pattern))
        is_exact = case_sensitive is not None
        return FoundPaths(Search(str(self), parts, case_sensitive is not False, is_exact, recurse_symlinks))

    def rglob(
        self, pattern: AnyPath, *, case_sensitive: bool | None = None, recurse_symlinks: bool = False
    ) -> FoundPaths:
        whole = os.path.join("**", pattern)
        return self.glob(whole, case_sensitive=case_sensitive, recurse_symlinks=recurse_symlinks)

    def walk(
        self,
        top_down: bool = True,
        on_error: Callable[[OSError], None] | None = None,
        follow_symlinks: bool = False,
    ) -> PathWalk:
        text = str(self)
        inner = Walk(text, top_down, on_error, follow_symlinks, not follow_symlinks)
        return PathWalk(inner, 2 if text == "." else 0)

    def absolute(self) -> Path:
        return self if self.is_absolute() else Path(os.getcwd(), self)

    def resolve(self, strict: bool = False) -> Path:
        return Path(os.path.realpath(self, strict=strict))

    def readlink(self) -> Path:
        return Path(os.readlink(self))

    def expanduser(self) -> Path:
        text = str(self)
        if not text.startswith("~"):
            return self
        found = os.path.expanduser(text)
        if found.startswith("~"):
            raise RuntimeError("Could not determine home directory.")
        return Path(found)

    def owner(self, *, follow_symlinks: bool = True) -> str:
        number = self.stat(follow_symlinks=follow_symlinks).st_uid
        found = owner_name(number, False)
        if not found:
            raise KeyError(f"getpwuid(): uid not found: {number}")
        return found

    def group(self, *, follow_symlinks: bool = True) -> str:
        number = self.stat(follow_symlinks=follow_symlinks).st_gid
        found = owner_name(number, True)
        if not found:
            raise KeyError(f"getgrgid(): gid not found: {number}")
        return found

    def touch(self, mode: int = 0o666, exist_ok: bool = True) -> None:
        if exist_ok:
            try:
                os.utime(self)
                return
            except OSError:
                pass
        flags = os.O_CREAT | os.O_WRONLY | (0 if exist_ok else os.O_EXCL)
        os.close(os.open(self, flags, mode))

    def mkdir(self, mode: int = 0o777, parents: bool = False, exist_ok: bool = False) -> None:
        try:
            os.mkdir(self, mode)
        except FileNotFoundError:
            above = self.parent
            if not parents or above == self:
                raise
            above.mkdir(parents=True, exist_ok=True)
            self.mkdir(mode, parents=False, exist_ok=exist_ok)
        except OSError:
            if not exist_ok or not self.is_dir():
                raise

    def chmod(self, mode: int) -> None:
        os.chmod(self, mode)

    def unlink(self, missing_ok: bool = False) -> None:
        try:
            os.unlink(self)
        except FileNotFoundError:
            if not missing_ok:
                raise

    def rmdir(self) -> None:
        os.rmdir(self)

    def rename(self, target: AnyPath) -> Path:
        os.rename(self, target)
        return Path(target)

    def replace(self, target: AnyPath) -> Path:
        os.replace(self, target)
        return Path(target)

    def symlink_to(self, target: AnyPath, target_is_directory: bool = False) -> None:
        os.symlink(target, self)

    def hardlink_to(self, target: AnyPath) -> None:
        os.link(target, self)


PosixPath = Path
PurePosixPath = PurePath


def PurePath__0() -> PurePath:
    return PurePath._of(".")


def PurePath__1(path: AnyPath) -> PurePath:
    return PurePath._of(normal(fspath(path)))


def Path__0() -> Path:
    return Path._of(".")


def Path__1(path: AnyPath) -> Path:
    return Path._of(normal(fspath(path)))
