from __future__ import annotations

import math
from typing import Final

AF_INET: Final = 2
AF_INET6: Final = 30
WRONG_LENGTH: Final = ""
TOO_LONG: Final = ""
LONGEST: Final = 9223372036.854775807


class gaierror(OSError):
    pass


class herror(OSError):
    pass


def gethostname() -> str:
    return ttw__native_fs_uname(1)


def gethostbyname(hostname: str) -> str:
    if hostname == "":
        return "0.0.0.0"
    found = ttw__native_fs_sock_resolve(hostname)
    if found == "":
        raise gaierror(ttw__native_fs_sock_failure())
    return found


def getfqdn(name: str = "") -> str:
    wanted = name.strip()
    if wanted in ("", "0.0.0.0", "::"):
        wanted = gethostname()
    found = ttw__native_fs_sock_host(wanted, True)
    if found == "":
        return wanted
    names = found.partition("\n\n")[0].split("\n")
    for known in names:
        if "." in known:
            return known
    return names[0]


def host_entry(name: str, by_address: bool) -> tuple[str, list[str], list[str]]:
    found = ttw__native_fs_sock_host(name, by_address)
    if found == "":
        unknown = ttw__native_fs_sock_unknown()
        if unknown == "":
            raise gaierror(ttw__native_fs_sock_failure())
        raise herror(unknown)
    names, _, addresses = found.partition("\n\n")
    known = names.split("\n")
    return known[0], known[1:], addresses.split("\n")


def gethostbyaddr(ip_address: str) -> tuple[str, list[str], list[str]]:
    if ip_address == "":
        raise OSError("wildcard resolved to multiple address")
    return host_entry(ip_address, True)


def gethostbyname_ex(hostname: str) -> tuple[str, list[str], list[str]]:
    return host_entry(hostname, False)


def getdefaulttimeout() -> float | None:
    seconds = ttw__native_fs_sock_timeout()
    if seconds < 0.0:
        return None
    return seconds


def setdefaulttimeout(timeout: int | float | None) -> None:
    if timeout is None:
        ttw__native_fs_sock_limit(-1.0)
        return
    seconds = float(timeout)
    if math.isnan(seconds):
        raise ValueError("Invalid value NaN (not a number)")
    if abs(seconds) >= LONGEST:
        raise OverflowError(TOO_LONG)
    if seconds < 0.0:
        raise ValueError("Timeout value out of range")
    if seconds == 0.0:
        raise ValueError("typethon has no socket that never waits, which is what a default timeout of 0 asks for")
    ttw__native_fs_sock_limit(math.ceil(seconds * 1e9) / 1e9)


def unbroken(text: str) -> str:
    if "\x00" in text:
        raise ValueError("embedded null character")
    return text


def inet_aton(ip_addr: str) -> bytes:
    return ttw__native_fs_sock_aton(unbroken(ip_addr))


def inet_ntoa(packed_ip: bytes) -> str:
    if len(packed_ip) != 4:
        raise OSError(WRONG_LENGTH)
    return ttw__native_fs_sock_ntop(AF_INET, packed_ip)


def inet_pton(address_family: int, ip_string: str) -> bytes:
    return ttw__native_fs_sock_pton(address_family, unbroken(ip_string))


def inet_ntop(address_family: int, packed_ip: bytes) -> str:
    if address_family not in (AF_INET, AF_INET6):
        raise ValueError(f"unknown address family {address_family}")
    if len(packed_ip) != (4 if address_family == AF_INET else 16):
        raise ValueError("invalid length of packed IP address string")
    return ttw__native_fs_sock_ntop(address_family, packed_ip)


__all__ = [
    "AF_INET",
    "AF_INET6",
    "gaierror",
    "getdefaulttimeout",
    "getfqdn",
    "gethostbyaddr",
    "gethostbyname",
    "gethostbyname_ex",
    "gethostname",
    "herror",
    "inet_aton",
    "inet_ntoa",
    "inet_ntop",
    "inet_pton",
    "setdefaulttimeout",
]
