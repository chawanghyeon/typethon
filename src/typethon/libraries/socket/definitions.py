from __future__ import annotations

from typing import Final

AF_INET: Final = 2
AF_INET6: Final = 30
WRONG_LENGTH: Final = ""


class gaierror(OSError):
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
    found = ttw__native_fs_sock_names(wanted)
    if found == "":
        return wanted
    names = found.split("\n")
    for known in names:
        if "." in known:
            return known
    return names[0]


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
    "getfqdn",
    "gethostbyname",
    "gethostname",
    "inet_aton",
    "inet_ntoa",
    "inet_ntop",
    "inet_pton",
]
