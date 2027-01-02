import os
import sys
import warnings
from typing import Final

from _system import owner_name
from typethon import inout

__all__ = ["GetPassWarning", "getpass", "getuser"]
__lacks__ = {"fallback_getpass": "call `getpass`, which shows what is typed only where it cannot hide it"}

WORDS: Final = 16


def terminal_keep(file: int, into: Raw[int]) -> bool: ...


def terminal_set(file: int, known: Raw[int], hides: bool) -> bool: ...


class GetPassWarning(UserWarning):
    pass


class Terminal:
    def __init__(self, file: int) -> None:
        self.file: int = file
        self.known: Raw[int] = raw_new(WORDS)
        for at in range(WORDS):
            raw_put(self.known, at, 0)
        self.is_hidden: bool = terminal_keep(file, self.known) and terminal_set(file, self.known, True)

    def __del__(self) -> None:
        if self.is_hidden:
            terminal_set(self.file, self.known, False)
        raw_free(self.known)


def without_end(line: str) -> str:
    if not line:
        raise EOFError
    return line.removesuffix("\n")


def line_of(file: int) -> str:
    return os.read(file, 4096).decode("utf-8", "surrogateescape") if file > 0 else sys.stdin.readline()


def asked[F: TextIO](prompt: str, file: int, stream: inout[F]) -> str:
    terminal = Terminal(file)
    if not terminal.is_hidden:
        warnings.warn("Can not control echo on the terminal.", GetPassWarning)
        stream.write("Warning: Password input may be echoed.\n")
    stream.write(prompt)
    stream.flush()
    made = without_end(line_of(file if terminal.is_hidden else 0))
    stream.write("\n")
    return made


def terminal_file() -> int:
    try:
        return os.open("/dev/tty", os.O_RDWR | os.O_NOCTTY)
    except OSError:
        return 0


def getpass(prompt: str = "Password: ", stream: None = None) -> str:
    file = terminal_file()
    if file == 0:
        return asked(prompt, 0, sys.stderr)
    with os.fdopen(file, "w") as screen:
        return asked(prompt, file, screen)


def getpass__stream[F: TextIO](prompt: str = "Password: ", *, stream: inout[F]) -> str:
    file = terminal_file()
    try:
        return asked(prompt, file, stream)
    finally:
        if file > 0:
            os.close(file)


def getuser() -> str:
    for name in ("LOGNAME", "USER", "LNAME", "USERNAME"):
        user = os.environ.get(name)
        if user:
            return user
    found = owner_name(os.getuid(), False)
    if not found:
        raise OSError("No username set in the environment")
    return found
