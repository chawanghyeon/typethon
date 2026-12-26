from __future__ import annotations

import sys
from typing import Self

from typethon import inout
from typethon.libraries.io.definitions import TextIO

LINE: int = 0
SOURCE_LINE: str = ""


class GetPassWarning(UserWarning):
    pass


class Screen(TextIO):
    def __init__(self, fd: int) -> None:
        self.ttw__shut: bool = False
        self.ttw__fd: int = fd

    def write(self: inout[Self], s: str) -> int:
        if self.ttw__fd >= 0:
            ttw__native_fs_tty_say(self.ttw__fd, s)
        else:
            sys.stderr.write(s)
        return len(s)

    def flush(self: inout[Self]) -> None:
        sys.stderr.flush()


def show_prompt(prompt: str, stream: inout[TextIO]) -> None:
    if prompt != "":
        stream.write(prompt)
        stream.flush()


def typed_line(tty: int) -> str:
    line = ttw__native_fs_tty_line(tty) if tty >= 0 else sys.stdin.readline()
    if line == "":
        raise EOFError
    return line.removesuffix("\n")


def fallback_getpass(prompt: str, stream: inout[TextIO]) -> str:
    sys.stderr.write(f"getpass.py:{LINE}: GetPassWarning: Can not control echo on the terminal.\n  {SOURCE_LINE}\n")
    stream.write("Warning: Password input may be echoed.\n")
    show_prompt(prompt, stream)
    return typed_line(-1)


def hidden_line(prompt: str, tty: int, stream: inout[TextIO]) -> str:
    fd = max(tty, 0)
    if not ttw__native_fs_tty_hush(fd):
        return fallback_getpass(prompt, stream)
    try:
        show_prompt(prompt, stream)
        return typed_line(tty)
    finally:
        ttw__native_fs_tty_restore(fd)
        stream.flush()


def asked(prompt: str, tty: int, stream: inout[TextIO]) -> str:
    try:
        password = hidden_line(prompt, tty, stream)
        stream.write("\n")
        return password
    finally:
        if tty >= 0:
            ttw__native_fs_fd_close(tty)


def getpass(prompt: str = "Password: ") -> str:
    tty = ttw__native_fs_tty_open()
    screen = Screen(tty)
    return asked(prompt, tty, screen)


def getpass_to(*, prompt: str = "Password: ", stream: inout[TextIO]) -> str:
    return asked(prompt, ttw__native_fs_tty_open(), stream)


def getuser() -> str:
    for name in ["LOGNAME", "USER", "LNAME", "USERNAME"]:
        user = ttw__native_fs_env(name)
        if user != "":
            return user
    found = ttw__native_fs_username()
    if found == "":
        raise OSError("No username set in the environment")
    return found


__all__ = ["GetPassWarning", "getpass", "getuser"]
