from __future__ import annotations

from typing import Final

PYTHON_VERSION: str = ""
LINKAGE: Final = ""
MAC_VERSION: Final = "/System/Library/CoreServices/SystemVersion.plist"


def system() -> str:
    return ttw__native_fs_uname(0)


def node() -> str:
    return ttw__native_fs_uname(1)


def release() -> str:
    return ttw__native_fs_uname(2)


def version() -> str:
    return ttw__native_fs_uname(3)


def machine() -> str:
    return ttw__native_fs_uname(4)


def python_version() -> str:
    return PYTHON_VERSION


def python_implementation() -> str:
    return "CPython"


def joined(parts: list[str]) -> str:
    text = "-".join([part.strip() for part in parts if part != ""]).replace(" ", "_")
    for c in '/\\:;"()':
        text = text.replace(c, "-")
    text = text.replace("unknown", "")
    while "--" in text:
        text = text.replace("--", "-")
    return text.rstrip("-")


def mac_release() -> str:
    with open(MAC_VERSION, encoding="utf-8") as file:
        text = file.read()
    return text.partition("<key>ProductVersion</key>")[2].partition("<string>")[2].partition("</string>")[0]


def platform(aliased: bool = False, terse: bool = False) -> str:
    kernel = system()
    cpu = machine()
    if kernel == "Darwin":
        if terse:
            return joined(["macOS", mac_release()])
        return joined(["macOS", mac_release(), cpu, "arm" if cpu == "arm64" else "i386", "64bit", LINKAGE])
    libc = ttw__native_fs_libc()
    if kernel != "Linux" or libc == "":
        raise OSError("typethon knows `platform.platform()` on macOS and on a Linux with glibc")
    return joined([kernel, release(), cpu, "with", libc.replace(" ", "")])


__all__ = ["machine", "node", "platform", "python_implementation", "python_version", "release", "system", "version"]
