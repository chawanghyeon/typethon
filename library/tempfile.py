import os
from typing import Self

from _system import FOLDER, is_kind
from _trees import remove_tree
from typethon import inout

__all__ = [
    "NamedTemporaryFile",
    "TMP_MAX",
    "TemporaryDirectory",
    "TemporaryFile",
    "gettempdir",
    "gettempprefix",
    "mkdtemp",
    "mkstemp",
]
__lacks__ = {
    "SpooledTemporaryFile": "write `TemporaryFile`, or `io.BytesIO` for what stays in memory",
    "gettempdirb": "write `os.fsencode(tempfile.gettempdir())`",
    "gettempprefixb": "write `b\"tmp\"`",
    "mktemp": "another program may take the name before this one does: write `mkstemp` or `mkdtemp`",
    "tempdir": "pass the folder as `dir=`, or set the environment variable `TMPDIR`",
}

TMP_MAX = 10000
LETTERS = "abcdefghijklmnopqrstuvwxyz0123456789_"
FOUND: list[str] = []


def gettempprefix() -> str:
    return "tmp"


def gettempdir() -> str:
    if len(FOUND) == 0:
        FOUND.append(usual_folder())
    return FOUND[0]


def usual_folder() -> str:
    named = [os.environ.get(name, "") for name in ("TMPDIR", "TEMP", "TMP")]
    tried = [os.path.abspath(name) for name in named if name != ""] + ["/tmp", "/var/tmp", "/usr/tmp", os.getcwd()]
    for folder in tried:
        if is_kind(folder, FOLDER, True) and os.access(folder, os.W_OK | os.X_OK):
            return folder
    raise os_error(2, f"No usable temporary directory found in {tried}", None)


def chance_name() -> str:
    letters: list[str] = []
    while len(letters) < 8:
        letters.extend([LETTERS[byte % 37] for byte in os.urandom(8) if byte < 222])
    return "".join(letters[:8])


def chance_path(suffix: str | None, prefix: str | None, folder: str) -> str:
    head = "tmp" if prefix is None else prefix
    return os.path.abspath(os.path.join(folder, f"{head}{chance_name()}{suffix or ''}"))


def folder_for(dir: AnyPath | None) -> str:
    return gettempdir() if dir is None else fspath(dir)


def mkdtemp(suffix: str | None = None, prefix: str | None = None, dir: AnyPath | None = None) -> str:
    folder = folder_for(dir)
    for _ in range(TMP_MAX):
        path = chance_path(suffix, prefix, folder)
        try:
            os.mkdir(path, 0o700)
        except FileExistsError:
            continue
        return path
    raise os_error(17, "No usable temporary directory name found", None)


def mkstemp(
    suffix: str | None = None, prefix: str | None = None, dir: AnyPath | None = None, text: bool = False
) -> tuple[int, str]:
    folder = folder_for(dir)
    for _ in range(TMP_MAX):
        path = chance_path(suffix, prefix, folder)
        try:
            return os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600), path
        except FileExistsError:
            continue
    raise os_error(17, "No usable temporary file name found", None)


def named_file(
    mode: str,
    buffering: int,
    suffix: str | None,
    prefix: str | None,
    dir: AnyPath | None,
    delete: bool,
    delete_on_close: bool,
) -> OpenFile:
    file, path = mkstemp(suffix, prefix, dir)
    raw = OpenFile(file, mode, buffering, True)
    raw.called(path, delete, delete_on_close)
    return raw


def unnamed_file(mode: str, buffering: int, suffix: str | None, prefix: str | None, dir: AnyPath | None) -> OpenFile:
    file, path = mkstemp(suffix, prefix, dir)
    os.unlink(path)
    return OpenFile(file, mode, buffering, True)


def NamedTemporaryFile(
    mode: str = "w+b",
    buffering: int = -1,
    encoding: str | None = None,
    newline: str | None = None,
    suffix: str | None = None,
    prefix: str | None = None,
    dir: AnyPath | None = None,
    delete: bool = True,
    *,
    errors: str | None = None,
    delete_on_close: bool = True,
) -> TextIO:
    must_be_text(buffering, newline)
    raw = named_file(mode, buffering, suffix, prefix, dir, delete, delete_on_close)
    return text_of_file(raw, mode, buffering, encoding, errors, newline)


def NamedTemporaryFile__bytes(
    mode: str = "w+b",
    buffering: int = -1,
    *,
    suffix: str | None = None,
    prefix: str | None = None,
    dir: AnyPath | None = None,
    delete: bool = True,
    delete_on_close: bool = True,
) -> BinaryIO:
    return BinaryIO(named_file(mode, buffering, suffix, prefix, dir, delete, delete_on_close), mode)


def TemporaryFile(
    mode: str = "w+b",
    buffering: int = -1,
    encoding: str | None = None,
    newline: str | None = None,
    suffix: str | None = None,
    prefix: str | None = None,
    dir: AnyPath | None = None,
    *,
    errors: str | None = None,
) -> TextIO:
    must_be_text(buffering, newline)
    return text_of_file(unnamed_file(mode, buffering, suffix, prefix, dir), mode, buffering, encoding, errors, newline)


def TemporaryFile__bytes(
    mode: str = "w+b",
    buffering: int = -1,
    *,
    suffix: str | None = None,
    prefix: str | None = None,
    dir: AnyPath | None = None,
) -> BinaryIO:
    return BinaryIO(unnamed_file(mode, buffering, suffix, prefix, dir), mode)


class TemporaryDirectory[T = str]:
    name: str

    def __init__(
        self,
        suffix: str | None = None,
        prefix: str | None = None,
        dir: AnyPath | None = None,
        ignore_cleanup_errors: bool = False,
        *,
        delete: bool = True,
    ) -> None:
        self.name = mkdtemp(suffix, prefix, dir)
        self.__ignores: bool = ignore_cleanup_errors
        self.__deletes: bool = delete

    def __repr__(self) -> str:
        return f"<TemporaryDirectory {self.name!r}>"

    def __del__(self: inout[Self]) -> None:
        if self.__deletes:
            self.__deletes = False
            try:
                remove_tree(self.name, True, True)
            except ValueError:
                pass

    def __enter__(self) -> str:
        return self.name

    def __exit__(self: inout[Self], *exc: object) -> None:
        if self.__deletes:
            self.cleanup()

    def cleanup(self: inout[Self]) -> None:
        self.__deletes = False
        if os.path.exists(self.name):
            remove_tree(self.name, self.__ignores, True)
