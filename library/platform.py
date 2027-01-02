import sys
from typing import NamedTuple

__all__ = [
    "architecture",
    "libc_ver",
    "mac_ver",
    "machine",
    "node",
    "platform",
    "processor",
    "python_branch",
    "python_implementation",
    "python_revision",
    "python_version",
    "python_version_tuple",
    "release",
    "system",
    "uname",
    "uname_result",
    "version",
]
__lacks__ = {
    "python_build": "a compiled program has no build of Python",
    "python_compiler": "a compiled program has no build of Python",
    "freedesktop_os_release": "read `/etc/os-release` with `open`",
    "win32_ver": "typethon runs on macOS and Linux",
    "win32_edition": "typethon runs on macOS and Linux",
    "java_ver": "typethon runs on macOS and Linux",
}


def machine_part(part: int) -> str: ...


def library_version() -> str: ...


class uname_result(NamedTuple):
    system: str
    node: str
    release: str
    version: str
    machine: str


def uname() -> uname_result:
    return uname_result(machine_part(0), machine_part(1), machine_part(2), machine_part(3), machine_part(4))


def system() -> str:
    return machine_part(0)


def node() -> str:
    return machine_part(1)


def release() -> str:
    return machine_part(2)


def version() -> str:
    return machine_part(3)


def machine() -> str:
    return machine_part(4)


def processor() -> str:
    if system() != "Darwin":
        return ""
    return "arm" if machine() == "arm64" else "i386"


def architecture() -> tuple[str, str]:
    return "64bit", "" if system() == "Darwin" else "ELF"


def python_implementation() -> str:
    return "CPython"


def python_version() -> str:
    return sys.version.partition(" ")[0]


def python_version_tuple() -> tuple[str, str, str]:
    parts = python_version().split(".")
    return parts[0], parts[1], parts[2]


def python_branch() -> str:
    return ""


def python_revision() -> str:
    return ""


def libc_ver() -> tuple[str, str]:
    found = library_version()
    return ("glibc", found) if found else ("", "")


def mac_ver() -> tuple[str, tuple[str, str, str], str]:
    if system() != "Darwin":
        return "", ("", "", ""), ""
    with open("/System/Library/CoreServices/SystemVersion.plist", encoding="utf-8") as file:
        text = file.read()
    found = text.partition("<key>ProductVersion</key>")[2].partition("<string>")[2].partition("</string>")[0]
    return found, ("", "", ""), machine()


def joined(parts: list[str]) -> str:
    text = "-".join([part.strip() for part in parts if part]).replace(" ", "_")
    for mark in '/\\:;"()':
        text = text.replace(mark, "-")
    text = text.replace("unknown", "")
    while "--" in text:
        text = text.replace("--", "-")
    return text.rstrip("-")


def platform(aliased: bool = False, terse: bool = False) -> str:
    kernel = system()
    if kernel == "Darwin":
        known = ["macOS", mac_ver()[0]]
        return joined(known if terse else known + [machine(), processor(), "64bit", "Mach-O"])
    name, found = libc_ver()
    if terse:
        return joined([kernel, release(), "with", name + found])
    return joined([kernel, release(), machine(), "with", name + found])
