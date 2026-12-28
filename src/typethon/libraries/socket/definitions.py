from __future__ import annotations

from enum import IntEnum
from typing import Final, NoReturn, Self

AF_UNSPEC: Final = 0
AF_UNIX: Final = 1
AF_INET: Final = 2
AF_INET6: Final = 30
SOCK_STREAM: Final = 1
SOCK_DGRAM: Final = 2
SOCK_RAW: Final = 3
SOL_SOCKET: Final = 0
SO_BROADCAST: Final = 0
SO_ERROR: Final = 0
SO_KEEPALIVE: Final = 0
SO_RCVBUF: Final = 0
SO_REUSEADDR: Final = 0
SO_REUSEPORT: Final = 0
SO_SNDBUF: Final = 0
SO_TYPE: Final = 0
SOMAXCONN: Final = 0
IPPROTO_IP: Final = 0
IPPROTO_IPV6: Final = 0
IPPROTO_TCP: Final = 0
IPPROTO_UDP: Final = 0
IPV6_V6ONLY: Final = 0
TCP_KEEPCNT: Final = 0
TCP_KEEPINTVL: Final = 0
TCP_NODELAY: Final = 0
SHUT_RD: Final = 0
SHUT_WR: Final = 0
SHUT_RDWR: Final = 0
MSG_DONTWAIT: Final = 0
MSG_PEEK: Final = 0
MSG_WAITALL: Final = 0
AI_CANONNAME: Final = 0
AI_NUMERICHOST: Final = 0
AI_PASSIVE: Final = 0
INADDR_ANY: Final = 0
WAITING: Final = 0
BACKLOG: Final = 0
WRONG_LENGTH: Final = ""
OMITTED: Final = -1e308
UNRESOLVED: Final = -1
TIMED_OUT: Final = -2


class AddressFamily(IntEnum):
    AF_UNSPEC = 0
    AF_UNIX = 1
    AF_INET = 2
    AF_INET6 = 30


class SocketKind(IntEnum):
    SOCK_STREAM = 1
    SOCK_DGRAM = 2
    SOCK_RAW = 3


class gaierror(OSError):
    pass


class herror(OSError):
    pass


def unresolved() -> NoReturn:
    ttw__native_fs_sock_failure()
    raise gaierror("unknown name")


def gethostname() -> str:
    return ttw__native_fs_uname(1)


def gethostbyname(hostname: str) -> str:
    if hostname == "":
        return "0.0.0.0"
    found = ttw__native_fs_sock_resolve(hostname)
    if found == "":
        unresolved()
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
        if ttw__native_fs_sock_unknown():
            ttw__native_fs_sock_failure()
            raise herror("unknown host")
        unresolved()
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


def waits(timeout: int | float | None) -> float:
    if timeout is None:
        return -1.0
    return ttw__native_fs_sock_patience(float(timeout))


def setdefaulttimeout(timeout: int | float | None) -> None:
    seconds = waits(timeout)
    if seconds == 0.0:
        raise ValueError("every connection fails with a default timeout of 0; write `setblocking(False)` of one socket")
    ttw__native_fs_sock_limit(seconds)


def ascii_host(host: str) -> str:
    if not host.isascii():
        raise NotImplementedError("typethon names a host in ASCII only; write the host in its `xn--` form")
    return host


def limit_of(timeout: int | float | None) -> float:
    if timeout is not None and float(timeout) == OMITTED:
        return ttw__native_fs_sock_timeout()
    return waits(timeout)


def checked_port(caller: str, port: int) -> int:
    if port < 0 or port > 65535:
        raise OverflowError(f"{caller}(): port must be 0-65535.")
    return port


def checked_flow(caller: str, flow: int) -> int:
    if flow < 0 or flow > 1048575:
        raise OverflowError(f"{caller}(): flowinfo must be 0-1048575.")
    return flow


def known_code(code: int) -> int:
    if code == UNRESOLVED:
        unresolved()
    return code


class socket:
    def __init__(self, family: int = -1, type: int = -1, proto: int = -1, *, ttw__number: int = 0) -> None:
        self.ttw__number: int = ttw__number
        if ttw__number == 0:
            domain = AF_INET if family == -1 else family
            kind = SOCK_STREAM if type == -1 else type
            self.ttw__number = ttw__native_socket_open(domain, kind, 0 if proto == -1 else proto)
        self.ttw__domain: int = ttw__native_socket_trait(self.ttw__number, 0)
        self.ttw__kind: int = ttw__native_socket_trait(self.ttw__number, 1)
        self.proto: int = ttw__native_socket_trait(self.ttw__number, 2)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()

    def __del__(self) -> None:
        ttw__native_socket_close(self.ttw__number)

    @property
    def family(self) -> AddressFamily:
        return AddressFamily(self.ttw__domain)

    @property
    def type(self) -> SocketKind:
        return SocketKind(self.ttw__kind)

    def fileno(self) -> int:
        return ttw__native_socket_fd(self.ttw__number)

    def close(self) -> None:
        ttw__native_socket_close(self.ttw__number)

    def shutdown(self, how: int) -> None:
        ttw__native_socket_shut(self.ttw__number, how)

    def settimeout(self, value: int | float | None) -> None:
        ttw__native_socket_limit(self.ttw__number, waits(value))

    def gettimeout(self) -> float | None:
        seconds = ttw__native_socket_patience(self.ttw__number)
        if seconds < 0.0:
            return None
        return seconds

    def setblocking(self, flag: bool) -> None:
        ttw__native_socket_limit(self.ttw__number, -1.0 if flag else 0.0)

    def getblocking(self) -> bool:
        return ttw__native_socket_patience(self.ttw__number) != 0.0

    def setsockopt(self, level: int, optname: int, value: int) -> None:
        ttw__native_socket_option(self.ttw__number, level, optname, value)

    def ttw__setsockopt__flag(self, level: int, optname: int, value: bool) -> None:
        ttw__native_socket_option(self.ttw__number, level, optname, int(value))

    def getsockopt(self, level: int, optname: int) -> int:
        return ttw__native_socket_option_of(self.ttw__number, level, optname)

    def ttw__expects_pair(self, caller: str) -> None:
        if self.ttw__domain == AF_UNIX:
            raise TypeError("a bytes-like object is required, not 'tuple'")
        if self.ttw__domain not in (AF_INET, AF_INET6):
            raise OSError(f"{caller}(): bad family")

    def ttw__expects_path(self, caller: str) -> None:
        if self.ttw__domain != AF_UNIX:
            family = "AF_INET6" if self.ttw__domain == AF_INET6 else "AF_INET"
            raise TypeError(f"{caller}(): {family} address must be tuple, not str")

    def ttw__expects_four(self, caller: str) -> None:
        if self.ttw__domain != AF_INET6:
            raise TypeError(f"typethon takes an address of four parts in `{caller}` of an `AF_INET6` socket only")

    def ttw__gives_pair(self, caller: str) -> None:
        if self.ttw__domain != AF_INET:
            raise NotImplementedError(
                f"typethon gives an address as `(host, port)`, which only a socket of `AF_INET` has, so `{caller}` "
                "works on such a socket only"
            )

    def ttw__reach(self, host: str, port: int, flow: int, scope: int) -> int:
        return known_code(ttw__native_socket_connect(self.ttw__number, host, port, flow, scope))

    def connect(self, address: tuple[str, int]) -> None:
        self.ttw__expects_pair("connect")
        ttw__native_socket_fail(self.ttw__reach(address[0], checked_port("connect", address[1]), 0, 0))

    def ttw__connect__path(self, address: str) -> None:
        self.ttw__expects_path("connect")
        ttw__native_socket_fail(self.ttw__reach(address, 0, 0, 0))

    def ttw__connect__four(self, address: tuple[str, int, int, int]) -> None:
        self.ttw__expects_four("connect")
        host, port, flow, scope = address
        ttw__native_socket_fail(
            self.ttw__reach(host, checked_port("connect", port), checked_flow("connect", flow), scope)
        )

    def connect_ex(self, address: tuple[str, int]) -> int:
        self.ttw__expects_pair("connect_ex")
        code = self.ttw__reach(address[0], checked_port("connect_ex", address[1]), 0, 0)
        return WAITING if code == TIMED_OUT else code

    def ttw__connect_ex__path(self, address: str) -> int:
        self.ttw__expects_path("connect_ex")
        code = self.ttw__reach(address, 0, 0, 0)
        return WAITING if code == TIMED_OUT else code

    def bind(self, address: tuple[str, int]) -> None:
        self.ttw__expects_pair("bind")
        host, port = address
        known_code(ttw__native_socket_bind(self.ttw__number, host, checked_port("bind", port), 0, 0) - 1)

    def ttw__bind__path(self, address: str) -> None:
        self.ttw__expects_path("bind")
        ttw__native_socket_bind(self.ttw__number, address, 0, 0, 0)

    def ttw__bind__four(self, address: tuple[str, int, int, int]) -> None:
        self.ttw__expects_four("bind")
        host, port, flow, scope = address
        place = checked_port("bind", port)
        known_code(ttw__native_socket_bind(self.ttw__number, host, place, checked_flow("bind", flow), scope) - 1)

    def listen(self, backlog: int = BACKLOG) -> None:
        ttw__native_socket_listen(self.ttw__number, max(backlog, 0))

    def accept(self) -> tuple[socket, tuple[str, int]]:
        self.ttw__gives_pair("accept")
        peer = socket(ttw__number=ttw__native_socket_accept(self.ttw__number))
        address = peer.ttw__address()
        return peer, address

    def ttw__address(self) -> tuple[str, int]:
        return ttw__native_socket_host(self.ttw__number), ttw__native_socket_port(self.ttw__number)

    def getsockname(self) -> tuple[str, int]:
        self.ttw__gives_pair("getsockname")
        ttw__native_socket_where(self.ttw__number, False)
        return self.ttw__address()

    def getpeername(self) -> tuple[str, int]:
        self.ttw__gives_pair("getpeername")
        ttw__native_socket_where(self.ttw__number, True)
        return self.ttw__address()

    def recv(self, bufsize: int, flags: int = 0) -> bytes:
        if bufsize < 0:
            raise ValueError("negative buffersize in recv")
        return ttw__native_socket_recv(self.ttw__number, bufsize, flags)

    def recvfrom(self, bufsize: int, flags: int = 0) -> tuple[bytes, tuple[str, int]]:
        if bufsize < 0:
            raise ValueError("negative buffersize in recvfrom")
        self.ttw__gives_pair("recvfrom")
        if self.ttw__kind != SOCK_DGRAM:
            raise NotImplementedError("a stream gives no address with its bytes; write `recv` in place of `recvfrom`")
        if bufsize == 0:
            ttw__native_socket_skip(self.ttw__number, flags)
            return b"", self.ttw__address()
        data = ttw__native_socket_recv(self.ttw__number, bufsize, flags)
        return data, self.ttw__address()

    def send(self, data: bytes, flags: int = 0) -> int:
        return ttw__native_socket_send(self.ttw__number, data, flags, False)

    def sendall(self, data: bytes, flags: int = 0) -> None:
        ttw__native_socket_send(self.ttw__number, data, flags, True)

    def sendto(self, data: bytes, address: tuple[str, int]) -> int:
        return self.ttw__sendto__flags(data, 0, address)

    def ttw__sendto__flags(self, data: bytes, flags: int, address: tuple[str, int]) -> int:
        self.ttw__expects_pair("sendto")
        host, port = address
        return known_code(ttw__native_socket_post(self.ttw__number, data, flags, host, checked_port("sendto", port)))

    def ttw__sendto__path(self, data: bytes, address: str) -> int:
        self.ttw__expects_path("sendto")
        return ttw__native_socket_post(self.ttw__number, data, 0, address, 0)


def create_connection(address: tuple[str, int], timeout: int | float | None = OMITTED) -> socket:
    host, port = address
    number = ttw__native_socket_dial(host, port, limit_of(timeout))
    if number == 0:
        unresolved()
    return socket(ttw__number=number)


def create_server(
    address: tuple[str, int], *, family: int = AF_INET, backlog: int | None = None, reuse_port: bool = False
) -> socket:
    server = socket(family, SOCK_STREAM)
    server.setsockopt(SOL_SOCKET, SO_REUSEADDR, 1)
    if reuse_port:
        server.setsockopt(SOL_SOCKET, SO_REUSEPORT, 1)
    if family == AF_INET6:
        server.setsockopt(IPPROTO_IPV6, IPV6_V6ONLY, 1)
    failed = 0
    reason = ""
    try:
        server.bind(address)
    except OSError as e:
        failed = e.errno or 0
        reason = e.strerror or ""
        if failed == 0:
            raise
    if failed != 0:
        ttw__native_fs_refuse(failed, f"{reason} (while attempting to bind on address {address!r})")
    server.listen(BACKLOG if backlog is None else backlog)
    return server


def found_addresses(
    host: str | None, port: int | str | None, family: int, type: int, proto: int, flags: int
) -> list[list[str]]:
    name = "" if host is None else host
    service = "" if port is None else str(port)
    found = ttw__native_socket_lookup(name, host is not None, service, family, type, proto, flags)
    if found == "":
        unresolved()
    return [line.split("\t") for line in found.split("\n") if line != ""]


def pairs_of(
    host: str | None, port: int | str | None, family: int = 0, type: int = 0, proto: int = 0, flags: int = 0
) -> list[tuple[AddressFamily, SocketKind, int, str, tuple[str, int]]]:
    return [
        (AddressFamily.AF_INET, SocketKind(int(row[0])), int(row[1]), row[6], (row[5], int(row[2])))
        for row in found_addresses(host, port, family, type, proto, flags)
    ]


def fours_of(
    host: str | None, port: int | str | None, family: int = 0, type: int = 0, proto: int = 0, flags: int = 0
) -> list[tuple[AddressFamily, SocketKind, int, str, tuple[str, int, int, int]]]:
    return [
        (
            AddressFamily.AF_INET6,
            SocketKind(int(row[0])),
            int(row[1]),
            row[6],
            (row[5], int(row[2]), int(row[3]), int(row[4])),
        )
        for row in found_addresses(host, port, family, type, proto, flags)
    ]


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
    return ttw__native_fs_sock_ntop(address_family, packed_ip)


__all__ = [
    "AF_INET",
    "AF_INET6",
    "AF_UNIX",
    "AF_UNSPEC",
    "AI_CANONNAME",
    "AI_NUMERICHOST",
    "AI_PASSIVE",
    "INADDR_ANY",
    "IPPROTO_IP",
    "IPPROTO_IPV6",
    "IPPROTO_TCP",
    "IPPROTO_UDP",
    "IPV6_V6ONLY",
    "MSG_DONTWAIT",
    "MSG_PEEK",
    "MSG_WAITALL",
    "SHUT_RD",
    "SHUT_RDWR",
    "SHUT_WR",
    "SOCK_DGRAM",
    "SOCK_RAW",
    "SOCK_STREAM",
    "SOL_SOCKET",
    "SOMAXCONN",
    "SO_BROADCAST",
    "SO_ERROR",
    "SO_KEEPALIVE",
    "SO_RCVBUF",
    "SO_REUSEADDR",
    "SO_REUSEPORT",
    "SO_SNDBUF",
    "SO_TYPE",
    "TCP_KEEPCNT",
    "TCP_KEEPINTVL",
    "TCP_NODELAY",
    "AddressFamily",
    "SocketKind",
    "create_connection",
    "create_server",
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
    "socket",
]
