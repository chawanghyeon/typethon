import sys
from collections.abc import Generator
from enum import IntEnum, IntFlag
from typing import Self

from _sockets import (
    Place,
    Wire,
    default_limit,
    limit_told,
    net_bind,
    net_listen,
    net_option,
    net_shut,
    net_told,
    place_of,
    set_default_limit,
    wire_over,
)
from errno import EAGAIN
from typethon import inout

__all__ = [
    "AF_INET",
    "AF_INET6",
    "AF_ROUTE",
    "AF_UNIX",
    "AF_UNSPEC",
    "AI_ADDRCONFIG",
    "AI_ALL",
    "AI_CANONNAME",
    "AI_NUMERICHOST",
    "AI_NUMERICSERV",
    "AI_PASSIVE",
    "AI_V4MAPPED",
    "AddressFamily",
    "AddressInfo",
    "EAI_AGAIN",
    "EAI_BADFLAGS",
    "EAI_FAIL",
    "EAI_FAMILY",
    "EAI_MEMORY",
    "EAI_NODATA",
    "EAI_NONAME",
    "EAI_OVERFLOW",
    "EAI_SERVICE",
    "EAI_SOCKTYPE",
    "EAI_SYSTEM",
    "INADDR_ANY",
    "INADDR_BROADCAST",
    "INADDR_LOOPBACK",
    "INADDR_NONE",
    "IPPROTO_ICMP",
    "IPPROTO_ICMPV6",
    "IPPROTO_IGMP",
    "IPPROTO_IP",
    "IPPROTO_IPV6",
    "IPPROTO_RAW",
    "IPPROTO_TCP",
    "IPPROTO_UDP",
    "IPV6_JOIN_GROUP",
    "IPV6_LEAVE_GROUP",
    "IPV6_MULTICAST_HOPS",
    "IPV6_MULTICAST_IF",
    "IPV6_MULTICAST_LOOP",
    "IPV6_UNICAST_HOPS",
    "IPV6_V6ONLY",
    "IP_ADD_MEMBERSHIP",
    "IP_DROP_MEMBERSHIP",
    "IP_MULTICAST_IF",
    "IP_MULTICAST_LOOP",
    "IP_MULTICAST_TTL",
    "IP_TOS",
    "IP_TTL",
    "MSG_CTRUNC",
    "MSG_DONTROUTE",
    "MSG_DONTWAIT",
    "MSG_EOR",
    "MSG_NOSIGNAL",
    "MSG_OOB",
    "MSG_PEEK",
    "MSG_TRUNC",
    "MSG_WAITALL",
    "MsgFlag",
    "NI_DGRAM",
    "NI_NAMEREQD",
    "NI_NOFQDN",
    "NI_NUMERICHOST",
    "NI_NUMERICSERV",
    "SHUT_RD",
    "SHUT_RDWR",
    "SHUT_WR",
    "SOCK_DGRAM",
    "SOCK_RAW",
    "SOCK_RDM",
    "SOCK_SEQPACKET",
    "SOCK_STREAM",
    "SOL_IP",
    "SOL_SOCKET",
    "SOL_TCP",
    "SOL_UDP",
    "SOMAXCONN",
    "SO_ACCEPTCONN",
    "SO_BROADCAST",
    "SO_DEBUG",
    "SO_DONTROUTE",
    "SO_ERROR",
    "SO_KEEPALIVE",
    "SO_LINGER",
    "SO_OOBINLINE",
    "SO_RCVBUF",
    "SO_RCVLOWAT",
    "SO_RCVTIMEO",
    "SO_REUSEADDR",
    "SO_REUSEPORT",
    "SO_SNDBUF",
    "SO_SNDLOWAT",
    "SO_SNDTIMEO",
    "SO_TYPE",
    "SocketKind",
    "TCP_FASTOPEN",
    "TCP_KEEPCNT",
    "TCP_KEEPINTVL",
    "TCP_MAXSEG",
    "TCP_NODELAY",
    "close",
    "create_connection",
    "create_server",
    "error",
    "gaierror",
    "getaddrinfo",
    "getdefaulttimeout",
    "getfqdn",
    "gethostbyaddr",
    "gethostbyname",
    "gethostbyname_ex",
    "gethostname",
    "has_dualstack_ipv6",
    "has_ipv6",
    "herror",
    "htonl",
    "htons",
    "inet_aton",
    "inet_ntoa",
    "inet_ntop",
    "inet_pton",
    "ntohl",
    "ntohs",
    "setdefaulttimeout",
    "socket",
    "socketpair",
    "timeout",
]
__lacks__ = {
    "fromfd": "write `socket.socket(fileno=os.dup(fd))`",
    "SocketType": "write `socket.socket`",
    "getservbyname": "write the number of the port",
    "getprotobyname": "write a constant such as `socket.IPPROTO_TCP`",
    "getnameinfo": "call `socket.gethostbyaddr(host)[0]`",
    "if_nameindex": "typethon lists no network interfaces",
}

if sys.platform == "darwin":
    class AddressFamily(IntEnum):
        AF_UNSPEC = 0
        AF_UNIX = 1
        AF_INET = 2
        AF_INET6 = 30
        AF_ROUTE = 17

    class SocketKind(IntEnum):
        SOCK_STREAM = 1
        SOCK_DGRAM = 2
        SOCK_RAW = 3
        SOCK_RDM = 4
        SOCK_SEQPACKET = 5

    class MsgFlag(IntFlag):
        MSG_OOB = 1
        MSG_PEEK = 2
        MSG_DONTROUTE = 4
        MSG_EOR = 8
        MSG_TRUNC = 16
        MSG_CTRUNC = 32
        MSG_WAITALL = 64
        MSG_DONTWAIT = 128
        MSG_NOSIGNAL = 524288

    class AddressInfo(IntFlag):
        AI_PASSIVE = 1
        AI_CANONNAME = 2
        AI_NUMERICHOST = 4
        AI_ALL = 256
        AI_ADDRCONFIG = 1024
        AI_V4MAPPED = 2048
        AI_NUMERICSERV = 4096

else:
    class AddressFamily(IntEnum):
        AF_UNSPEC = 0
        AF_UNIX = 1
        AF_INET = 2
        AF_INET6 = 10
        AF_ROUTE = 16

    class SocketKind(IntEnum):
        SOCK_STREAM = 1
        SOCK_DGRAM = 2
        SOCK_RAW = 3
        SOCK_RDM = 4
        SOCK_SEQPACKET = 5

    class MsgFlag(IntFlag):
        MSG_OOB = 1
        MSG_PEEK = 2
        MSG_DONTROUTE = 4
        MSG_CTRUNC = 8
        MSG_TRUNC = 32
        MSG_DONTWAIT = 64
        MSG_EOR = 128
        MSG_WAITALL = 256
        MSG_NOSIGNAL = 16384

    class AddressInfo(IntFlag):
        AI_PASSIVE = 1
        AI_CANONNAME = 2
        AI_NUMERICHOST = 4
        AI_V4MAPPED = 8
        AI_ALL = 16
        AI_ADDRCONFIG = 32
        AI_NUMERICSERV = 1024

AF_UNSPEC = AddressFamily.AF_UNSPEC
AF_UNIX = AddressFamily.AF_UNIX
AF_INET = AddressFamily.AF_INET
AF_INET6 = AddressFamily.AF_INET6
AF_ROUTE = AddressFamily.AF_ROUTE
SOCK_STREAM = SocketKind.SOCK_STREAM
SOCK_DGRAM = SocketKind.SOCK_DGRAM
SOCK_RAW = SocketKind.SOCK_RAW
SOCK_RDM = SocketKind.SOCK_RDM
SOCK_SEQPACKET = SocketKind.SOCK_SEQPACKET
MSG_OOB = MsgFlag.MSG_OOB
MSG_PEEK = MsgFlag.MSG_PEEK
MSG_DONTROUTE = MsgFlag.MSG_DONTROUTE
MSG_CTRUNC = MsgFlag.MSG_CTRUNC
MSG_DONTWAIT = MsgFlag.MSG_DONTWAIT
MSG_EOR = MsgFlag.MSG_EOR
MSG_NOSIGNAL = MsgFlag.MSG_NOSIGNAL
MSG_TRUNC = MsgFlag.MSG_TRUNC
MSG_WAITALL = MsgFlag.MSG_WAITALL
AI_PASSIVE = AddressInfo.AI_PASSIVE
AI_CANONNAME = AddressInfo.AI_CANONNAME
AI_NUMERICHOST = AddressInfo.AI_NUMERICHOST
AI_ADDRCONFIG = AddressInfo.AI_ADDRCONFIG
AI_ALL = AddressInfo.AI_ALL
AI_NUMERICSERV = AddressInfo.AI_NUMERICSERV
AI_V4MAPPED = AddressInfo.AI_V4MAPPED
SOL_IP = 0
SOL_TCP = 6
SOL_UDP = 17
IPPROTO_IP = 0
IPPROTO_ICMP = 1
IPPROTO_IGMP = 2
IPPROTO_TCP = 6
IPPROTO_UDP = 17
IPPROTO_IPV6 = 41
IPPROTO_ICMPV6 = 58
IPPROTO_RAW = 255
TCP_NODELAY = 1
SHUT_RD = 0
SHUT_WR = 1
SHUT_RDWR = 2
INADDR_ANY = 0
INADDR_BROADCAST = 4294967295
INADDR_LOOPBACK = 2130706433
INADDR_NONE = 4294967295

if sys.platform == "darwin":
    SOL_SOCKET = 65535
    SO_ACCEPTCONN = 2
    SO_BROADCAST = 32
    SO_DEBUG = 1
    SO_DONTROUTE = 16
    SO_ERROR = 4103
    SO_KEEPALIVE = 8
    SO_LINGER = 128
    SO_OOBINLINE = 256
    SO_RCVBUF = 4098
    SO_RCVLOWAT = 4100
    SO_RCVTIMEO = 4102
    SO_REUSEADDR = 4
    SO_REUSEPORT = 512
    SO_SNDBUF = 4097
    SO_SNDLOWAT = 4099
    SO_SNDTIMEO = 4101
    SO_TYPE = 4104
    SOMAXCONN = 128
    IPV6_V6ONLY = 27
    IPV6_JOIN_GROUP = 12
    IPV6_LEAVE_GROUP = 13
    IPV6_MULTICAST_HOPS = 10
    IPV6_MULTICAST_IF = 9
    IPV6_MULTICAST_LOOP = 11
    IPV6_UNICAST_HOPS = 4
    IP_ADD_MEMBERSHIP = 12
    IP_DROP_MEMBERSHIP = 13
    IP_MULTICAST_IF = 9
    IP_MULTICAST_LOOP = 11
    IP_MULTICAST_TTL = 10
    IP_TOS = 3
    IP_TTL = 4
    TCP_FASTOPEN = 261
    TCP_KEEPCNT = 258
    TCP_KEEPINTVL = 257
    TCP_MAXSEG = 2
    EAI_AGAIN = 2
    EAI_BADFLAGS = 3
    EAI_FAIL = 4
    EAI_FAMILY = 5
    EAI_MEMORY = 6
    EAI_NODATA = 7
    EAI_NONAME = 8
    EAI_OVERFLOW = 14
    EAI_SERVICE = 9
    EAI_SOCKTYPE = 10
    EAI_SYSTEM = 11
    NI_DGRAM = 16
    NI_NAMEREQD = 4
    NI_NOFQDN = 1
    NI_NUMERICHOST = 2
    NI_NUMERICSERV = 8
else:
    SOL_SOCKET = 1
    SO_ACCEPTCONN = 30
    SO_BROADCAST = 6
    SO_DEBUG = 1
    SO_DONTROUTE = 5
    SO_ERROR = 4
    SO_KEEPALIVE = 9
    SO_LINGER = 13
    SO_OOBINLINE = 10
    SO_RCVBUF = 8
    SO_RCVLOWAT = 18
    SO_RCVTIMEO = 20
    SO_REUSEADDR = 2
    SO_REUSEPORT = 15
    SO_SNDBUF = 7
    SO_SNDLOWAT = 19
    SO_SNDTIMEO = 21
    SO_TYPE = 3
    SOMAXCONN = 4096
    IPV6_V6ONLY = 26
    IPV6_JOIN_GROUP = 20
    IPV6_LEAVE_GROUP = 21
    IPV6_MULTICAST_HOPS = 18
    IPV6_MULTICAST_IF = 17
    IPV6_MULTICAST_LOOP = 19
    IPV6_UNICAST_HOPS = 16
    IP_ADD_MEMBERSHIP = 35
    IP_DROP_MEMBERSHIP = 36
    IP_MULTICAST_IF = 32
    IP_MULTICAST_LOOP = 34
    IP_MULTICAST_TTL = 33
    IP_TOS = 1
    IP_TTL = 2
    TCP_FASTOPEN = 23
    TCP_KEEPCNT = 6
    TCP_KEEPINTVL = 5
    TCP_MAXSEG = 2
    EAI_AGAIN = -3
    EAI_BADFLAGS = -1
    EAI_FAIL = -4
    EAI_FAMILY = -6
    EAI_MEMORY = -10
    EAI_NODATA = -5
    EAI_NONAME = -2
    EAI_OVERFLOW = -12
    EAI_SERVICE = -8
    EAI_SOCKTYPE = -7
    EAI_SYSTEM = -11
    NI_DGRAM = 16
    NI_NAMEREQD = 8
    NI_NOFQDN = 4
    NI_NUMERICHOST = 1
    NI_NUMERICSERV = 2

has_ipv6 = True
error = OSError
timeout = TimeoutError

Address = str | tuple[str, int] | tuple[str, int, int, int]


def net_open(family: int, kind: int, proto: int) -> int: ...


def net_pair(family: int, kind: int, proto: int, into: Raw[int]) -> int: ...


def net_find(host: str, has_host: bool, service: str, plan: Raw[int]) -> str: ...


def file_share(file: int) -> int: ...


def host_entry(name: str, family: int, wrong: Raw[int]) -> str: ...


def host_name(wrong: Raw[int]) -> str: ...


def address_shown(family: int, data: str) -> str: ...


def address_read(family: int, text: str, loosely: bool, found: Raw[int]) -> str: ...


class herror(OSError):
    pass


class gaierror(OSError):
    pass


def getdefaulttimeout() -> float | None:
    return default_limit()


def setdefaulttimeout(timeout: int | float | None) -> None:
    set_default_limit(limit_told(timeout))


class Row:
    def __init__(self, line: str) -> None:
        self.parts: list[str] = line.split("\t")

    def number(self, at: int) -> int:
        return int(self.parts[at])

    def place(self) -> Place:
        return Place(self.parts[4], self.number(0), self.number(5), self.number(6), self.number(7))


def whole(text: str) -> str:
    if "\0" in text:
        raise ValueError("embedded null character")
    return text


def rows_of(host: str | None, service: str, family: int, kind: int, proto: int, flags: int) -> list[Row]:
    if host is not None and not host.isascii():
        raise NotImplementedError("typethon names a host in ASCII only; write the host in its `xn--` form")
    wanted = whole(host or "")
    asked = whole(service)
    plan: Raw[int] = raw_new(4)
    for at, part in enumerate((family, kind, proto, flags)):
        raw_put(plan, at, part)
    found = net_find(wanted, host is not None, asked, plan)
    code = raw_at(plan, 0)
    raw_free(plan)
    if code != 0:
        raise gaierror(code, found)
    return [Row(line) for line in found.splitlines()]


def found_host(host: str, family: int) -> str:
    if host == "":
        return "::" if family == AF_INET6 else "0.0.0.0"
    if host == "<broadcast>":
        return "255.255.255.255"
    return rows_of(host, "", family, SOCK_DGRAM, 0, 0)[0].parts[4]


def port_checked(port: int, caller: str) -> int:
    if port < 0 or port > 65535:
        raise OverflowError(f"{caller}(): port must be 0-65535.")
    return port


def place_told(address: Address, family: int, caller: str) -> Place:
    match address:
        case str():
            if family != AF_UNIX:
                name = "AF_INET6" if family == AF_INET6 else "AF_INET"
                raise TypeError(f"{caller}(): {name} address must be tuple, not str")
            if len(address.encode()) > (103 if sys.platform == "darwin" else 107):
                raise OSError("AF_UNIX path too long")
            return Place(address, family)
        case (host, port):
            if family == AF_UNIX:
                raise TypeError("a bytes-like object is required, not 'tuple'")
            return Place(found_host(host, family), family, port_checked(port, caller))
        case (host, port, flow, scope):
            if family != AF_INET6:
                raise TypeError(f"{caller}(): AF_INET address must be a pair (host, port)")
            if flow < 0 or flow > 1048575:
                raise OverflowError(f"{caller}(): flowinfo must be 0-1048575.")
            return Place(found_host(host, family), family, port_checked(port, caller), flow, scope)


def pair_of(place: Place, caller: str) -> tuple[str, int]:
    if place.at(0) != AF_INET:
        raise NotImplementedError(
            f"`{caller}` gives an address as `(host, port)`, which only a socket of `AF_INET` has"
        )
    return place.host, place.at(1)


class SocketFile(OpenFile):
    def __init__(self, wire: Wire, how: str, buffering: int) -> None:
        super().__init__(None, how, buffering, False)
        self.is_closed = False
        self.wire: Wire | None = wire
        self.name = f"{wire.file}"
        self.shown = self.name

    def must_wire(self) -> Wire:
        wire = self.wire
        if wire is None:
            raise ValueError("I/O operation on closed file.")
        return wire

    def pull(self: inout[Self], into: str, at: int, room: int) -> int:
        return self.must_wire().pull(into, at, room)

    def push(self: inout[Self], data: str, at: int, count: int) -> int:
        wire = self.must_wire()
        return wire.push(data, at, count, wire.until())

    def move(self: inout[Self], by: int, whence: int) -> int:
        return -29

    def rest(self: inout[Self]) -> int:
        return 0

    def end(self: inout[Self]) -> int:
        self.wire = None
        return 0

    def number(self) -> int:
        wire = self.wire
        return -1 if wire is None else wire.file


class socket:
    def __init__(self, wire: Wire, family: int, kind: int, proto: int) -> None:
        self.__wire: Wire | None = wire
        self.__family: int = family
        self.__kind: int = kind
        self.__proto: int = proto

    @inner
    def wire(self) -> Wire:
        wire = self.__wire
        if wire is None:
            done(-9)
            raise ValueError
        return wire

    @property
    def family(self) -> AddressFamily:
        return AddressFamily(self.__family)

    @property
    def type(self) -> SocketKind:
        return SocketKind(self.__kind)

    @property
    def proto(self) -> int:
        return self.__proto

    def __repr__(self) -> str:
        wire = self.__wire
        head = f"fd={self.fileno()}, family={self.__family}, type={self.__kind}, proto={self.__proto}"
        if wire is None:
            return f"<socket.socket [closed] {head}>"
        for name, of_peer in (("laddr", False), ("raddr", True)):
            try:
                place = place_of(wire.file, of_peer)
            except OSError:
                continue
            address = repr(place.host) if place.at(0) == AF_UNIX else repr((place.host, place.at(1)))
            if place.at(0) == AF_INET6:
                address = repr((place.host, place.at(1), place.at(2), place.at(3)))
            head += f", {name}={address}"
        return f"<socket.socket {head}>"

    def __enter__(self) -> Self:
        return self

    def __exit__(self: inout[Self], *exc: object) -> None:
        self.close()

    def fileno(self) -> int:
        wire = self.__wire
        return -1 if wire is None else wire.file

    def close(self: inout[Self]) -> None:
        self.__wire = None

    def detach(self: inout[Self]) -> int:
        wire = self.__wire
        self.__wire = None
        return -1 if wire is None else wire.let_go()

    def dup(self) -> socket:
        wire = self.wire()
        return socket(wire_over(done(file_share(wire.file)), wire.limit), self.__family, self.__kind, self.__proto)

    def shutdown(self, how: int) -> None:
        done(net_shut(self.wire().file, how))

    def settimeout(self, value: int | float | None) -> None:
        limit = limit_told(value)
        self.wire().set_limit(limit)

    def gettimeout(self) -> float | None:
        wire = self.__wire
        return None if wire is None else wire.limit

    @property
    def timeout(self) -> float | None:
        return self.gettimeout()

    def setblocking(self, flag: bool) -> None:
        self.wire().set_limit(None if flag else 0.0)

    def getblocking(self) -> bool:
        return self.wire().limit != 0.0

    def setsockopt(self, level: int, optname: int, value: int | bool) -> None:
        done(net_option(self.wire().file, level, optname, int(value)))

    def getsockopt(self, level: int, optname: int) -> int:
        wire = self.wire()
        into: Raw[int] = raw_new(1)
        code = net_told(wire.file, level, optname, into)
        found = raw_at(into, 0)
        raw_free(into)
        done(code)
        return found

    def connect(self, address: Address) -> None:
        wire = self.wire()
        done(-wire.reach(place_told(address, self.__family, "connect")))

    def connect_ex(self, address: Address) -> int:
        wire = self.wire()
        place = place_told(address, self.__family, "connect_ex")
        try:
            return wire.reach(place)
        except TimeoutError:
            return EAGAIN

    def bind(self, address: Address) -> None:
        wire = self.wire()
        place = place_told(address, self.__family, "bind")
        done(net_bind(wire.file, place.host, place.parts))

    def listen(self, backlog: int = 128) -> None:
        done(net_listen(self.wire().file, max(backlog, 0)))

    def accept(self) -> tuple[socket, tuple[str, int]]:
        if self.__family != AF_INET:
            pair_of(Place("", self.__family), "accept")
        wire = wire_over(self.wire().taken(), default_limit())
        place = place_of(wire.file, True)
        return socket(wire, self.__family, self.__kind, self.__proto), pair_of(place, "accept")

    def getsockname(self) -> tuple[str, int]:
        return pair_of(place_of(self.wire().file, False), "getsockname")

    def getpeername(self) -> tuple[str, int]:
        return pair_of(place_of(self.wire().file, True), "getpeername")

    def recv(self, bufsize: int, flags: int = 0) -> bytes:
        if bufsize < 0:
            raise ValueError("negative buffersize in recv")
        wire = self.wire()
        if bufsize == 0:
            return b""
        block = raw_text_new(bufsize)
        size = wire.pull(block, 0, bufsize) if flags == 0 else wire.pull_from(block, bufsize, flags)[0]
        return bytes(raw_text_end(block, size, size)) if size > 0 else b""

    def recv_into(self, buffer: inout[bytearray], nbytes: int = 0, flags: int = 0) -> int:
        part = self.recv(nbytes or len(buffer), flags)
        buffer[: len(part)] = part
        return len(part)

    def recvfrom(self, bufsize: int, flags: int = 0) -> tuple[bytes, tuple[str, int]]:
        if bufsize < 0:
            raise ValueError("negative buffersize in recvfrom")
        if self.__kind != SOCK_DGRAM:
            raise NotImplementedError("a stream gives no address with its bytes; write `recv` in place of `recvfrom`")
        block = raw_text_new(bufsize)
        size, place = self.wire().pull_from(block, bufsize, flags)
        data = bytes(raw_text_end(block, size, size)) if size > 0 else b""
        return data, pair_of(place, "recvfrom")

    def send(self, data: bytes | bytearray, flags: int = 0) -> int:
        wire = self.wire()
        given = bytes_seen(data)
        if flags != 0:
            return wire.push_to(given.held, flags, Place("", 0))
        return wire.push(given.held, 0, len(given), wire.until())

    def sendall(self, data: bytes | bytearray) -> None:
        wire = self.wire()
        given = bytes_seen(data)
        until = wire.until()
        sent = 0
        while sent < len(given):
            sent += wire.push(given.held, sent, len(given) - sent, until)

    def sendall__2(self, data: bytes | bytearray, flags: int) -> None:
        sent = 0
        while sent < len(data):
            sent += self.send(data[sent:], flags)

    def sendto(self, data: bytes | bytearray, address: Address) -> int:
        return self.sendto__3(data, 0, address)

    def sendto__3(self, data: bytes | bytearray, flags: int, address: Address) -> int:
        wire = self.wire()
        given = bytes_seen(data)
        return wire.push_to(given.held, flags, place_told(address, self.__family, "sendto"))

    def makefile(
        self,
        mode: str = "r",
        buffering: int | None = None,
        *,
        encoding: str | None = None,
        errors: str | None = None,
        newline: str | None = None,
    ) -> TextIO:
        size = -1 if buffering is None else buffering
        raw = SocketFile(self.wire(), mode, size)
        return text_of_file(raw, mode, size, encoding, errors, newline)

    def makefile__bytes(self, mode: str, buffering: int | None = None) -> BinaryIO:
        return BinaryIO(SocketFile(self.wire(), mode, -1 if buffering is None else buffering), mode)


def socket__made(family: int = -1, type: int = -1, proto: int = -1, fileno: int | None = None) -> socket:
    if fileno is not None:
        return socket_over(fileno, default_limit(), proto)
    domain = int(AF_INET) if family == -1 else family
    kind = int(SOCK_STREAM) if type == -1 else type
    file = done(net_open(domain, kind, max(proto, 0)))
    return socket(wire_over(file, default_limit()), domain, kind, max(proto, 0))


def socket_over(file: int, limit: float | None, proto: int) -> socket:
    family = place_of(file, False).at(0)
    into: Raw[int] = raw_new(1)
    code = net_told(file, SOL_SOCKET, SO_TYPE, into)
    kind = raw_at(into, 0)
    raw_free(into)
    done(code)
    return socket(wire_over(file, limit), family, kind, max(proto, 0))


def close(fd: int) -> None:
    done(file_close(fd))


def socketpair(family: int = AF_UNIX, type: int = SOCK_STREAM, proto: int = 0) -> tuple[socket, socket]:
    into: Raw[int] = raw_new(2)
    code = net_pair(family, type, proto, into)
    first = raw_at(into, 0)
    second = raw_at(into, 1)
    raw_free(into)
    done(code)
    limit = default_limit()
    return socket(wire_over(first, limit), family, type, proto), socket(wire_over(second, limit), family, type, proto)


def create_connection__timeout(
    address: tuple[str, int], timeout: int | float | None, source_address: tuple[str, int] | None = None
) -> socket:
    return connected(address, limit_told(timeout), source_address)


def create_connection(address: tuple[str, int], *, source_address: tuple[str, int] | None = None) -> socket:
    return connected(address, default_limit(), source_address)


def connected(address: tuple[str, int], limit: float | None, source: tuple[str, int] | None) -> socket:
    host, port = address
    failed: OSError | None = None
    for row in rows_of(host, str(port), 0, SOCK_STREAM, 0, 0):
        try:
            file = done(net_open(row.number(0), row.number(1), row.number(2)))
            made = socket(wire_over(file, limit), row.number(0), row.number(1), row.number(2))
            if source is not None:
                made.bind(source)
            done(-made.wire().reach(row.place()))
            return made
        except OSError as error:
            failed = error
    if failed is None:
        raise OSError("getaddrinfo returns an empty list")
    raise failed


def create_server(
    address: tuple[str, int],
    *,
    family: int = AF_INET,
    backlog: int | None = None,
    reuse_port: bool = False,
    dualstack_ipv6: bool = False,
) -> socket:
    if dualstack_ipv6 and family != AF_INET6:
        raise ValueError("dualstack_ipv6 requires AF_INET6 family")
    server = socket__made(family, SOCK_STREAM)
    server.setsockopt(SOL_SOCKET, SO_REUSEADDR, 1)
    if reuse_port:
        server.setsockopt(SOL_SOCKET, SO_REUSEPORT, 1)
    if family == AF_INET6:
        server.setsockopt(IPPROTO_IPV6, IPV6_V6ONLY, int(not dualstack_ipv6))
    try:
        server.bind(address)
    except OSError as error:
        code = error.errno
        if code is None or isinstance(error, gaierror):
            raise
        raise os_error(code, f"{error.strerror} (while attempting to bind on address {address!r})") from None
    server.listen(128 if backlog is None else backlog)
    return server


def has_dualstack_ipv6() -> bool:
    return True


def getaddrinfo(
    host: str | None, port: int | str | None, family: int = 0, type: int = 0, proto: int = 0, flags: int = 0
) -> list[tuple[AddressFamily, SocketKind, int, str, tuple[str, int] | tuple[str, int, int, int]]]:
    found: list[tuple[AddressFamily, SocketKind, int, str, tuple[str, int] | tuple[str, int, int, int]]] = []
    for row in rows_of(host, "" if port is None else str(port), family, type, proto, flags):
        place = row.place()
        address: tuple[str, int] | tuple[str, int, int, int] = (place.host, place.at(1))
        if row.number(0) == AF_INET6:
            address = (place.host, place.at(1), place.at(2), place.at(3))
        found.append((AddressFamily(row.number(0)), SocketKind(row.number(1)), row.number(2), row.parts[3], address))
    return found


def gethostname() -> str:
    wrong: Raw[int] = raw_new(1)
    name = host_name(wrong)
    code = raw_at(wrong, 0)
    raw_free(wrong)
    done(code)
    return name


def entry_of(name: str, family: int) -> tuple[str, list[str], list[str]]:
    wanted = whole(name)
    wrong: Raw[int] = raw_new(1)
    raw_put(wrong, 0, 0)
    found = host_entry(wanted, family, wrong)
    code = raw_at(wrong, 0)
    raw_free(wrong)
    if code != 0:
        raise herror(code, found)
    names, _, addresses = found.partition("\n\n")
    known = names.split("\n")
    return known[0], known[1:], addresses.split("\n")


def gethostbyname(hostname: str) -> str:
    return found_host(hostname, AF_INET)


def gethostbyname_ex(hostname: str) -> tuple[str, list[str], list[str]]:
    found_host(hostname, AF_INET)
    return entry_of(hostname, 0)


def gethostbyaddr(ip_address: str) -> tuple[str, list[str], list[str]]:
    if ip_address == "":
        raise OSError("wildcard resolved to multiple address")
    row = rows_of(ip_address, "", 0, SOCK_DGRAM, 0, 0)[0]
    return entry_of(row.parts[4], row.number(0))


def getfqdn(name: str = "") -> str:
    wanted = name.strip()
    if wanted in ("", "0.0.0.0", "::"):
        wanted = gethostname()
    try:
        first, others, _ = gethostbyaddr(wanted)
    except OSError:
        return wanted
    return next((one for one in [first] + others if "." in one), first)


def packed(family: int, text: str, loosely: bool) -> bytes:
    given = whole(text)
    found: Raw[int] = raw_new(1)
    made = address_read(family, given, loosely, found)
    code = raw_at(found, 0)
    raw_free(found)
    done(code)
    if code == 0:
        raise OSError("illegal IP address string passed to inet_aton" if loosely else WRONG_TEXT)
    return bytes(made)


WRONG_TEXT = "illegal IP address string passed to inet_pton"


def inet_aton(ip_addr: str) -> bytes:
    return packed(AF_INET, ip_addr, True)


def inet_pton(address_family: int, ip_string: str) -> bytes:
    return packed(address_family, ip_string, False)


def inet_ntoa(packed_ip: bytes) -> str:
    if len(packed_ip) != 4:
        raise OSError("packed IP wrong length for inet_ntoa")
    return address_shown(AF_INET, packed_ip.held)


def inet_ntop(address_family: int, packed_ip: bytes) -> str:
    if address_family not in (AF_INET, AF_INET6):
        raise ValueError(f"unknown address family {address_family}")
    if len(packed_ip) != (4 if address_family == AF_INET else 16):
        raise ValueError("invalid length of packed IP address string")
    return address_shown(address_family, packed_ip.held)


def turned(number: int, count: int) -> int:
    if number < 0:
        raise ValueError("Cannot convert negative int")
    if number >= 1 << count * 8:
        raise OverflowError(f"Python int too large for C uint{count * 8}_t")
    made = 0
    for at in range(count):
        made |= (number >> at * 8 & 255) << (count - 1 - at) * 8
    return made


def htons(integer: int, /) -> int:
    return turned(integer, 2)


def ntohs(integer: int, /) -> int:
    return turned(integer, 2)


def htonl(integer: int, /) -> int:
    return turned(integer, 4)


def ntohl(integer: int, /) -> int:
    return turned(integer, 4)
