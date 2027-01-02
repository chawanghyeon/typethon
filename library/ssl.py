from enum import IntEnum
from socket import SOCK_STREAM, socket
from typing import Self

from _sockets import SSLCertVerificationError, SSLError, TlsClient, default_limit, place_of
from typethon import inout

__all__ = [
    "CERT_NONE",
    "CERT_OPTIONAL",
    "CERT_REQUIRED",
    "SSLCertVerificationError",
    "SSLContext",
    "SSLError",
    "VerifyMode",
    "_create_unverified_context",
    "create_default_context",
]
__lacks__ = {
    "_create_default_https_context": "give a context to each request, as `urlopen(url, context=context)`",
    "_create_stdlib_context": "write `ssl.create_default_context()`",
    "PROTOCOL_TLS": "typethon connects with TLS 1.2 or later; write `ssl.create_default_context()`",
    "PROTOCOL_TLS_CLIENT": "typethon connects with TLS 1.2 or later; write `ssl.create_default_context()`",
    "PROTOCOL_TLS_SERVER": "typethon has no TLS server; put the server behind a proxy",
    "TLSVersion": "typethon connects with TLS 1.2 or later; write `ssl.create_default_context()`",
    "SSLSocket": "a socket that `context.wrap_socket(sock, server_hostname=host)` gives is a `socket.socket`",
    "wrap_socket": "write `context.wrap_socket(sock, server_hostname=host)`, which checks the server",
    "Purpose": "typethon has no TLS server; write `ssl.create_default_context()`",
}


class VerifyMode(IntEnum):
    CERT_NONE = 0
    CERT_OPTIONAL = 1
    CERT_REQUIRED = 2


CERT_NONE = VerifyMode.CERT_NONE
CERT_OPTIONAL = VerifyMode.CERT_OPTIONAL
CERT_REQUIRED = VerifyMode.CERT_REQUIRED


class Settings:
    def __init__(self, trusted: str) -> None:
        self.names: bool = True
        self.mode: VerifyMode = CERT_REQUIRED
        self.trusted: str = trusted
        self.client: TlsClient | None = None

    def secure(self: inout[Self], sock: socket, host: str) -> None:
        if self.client is None:
            self.client = TlsClient(self.mode != CERT_NONE, self.trusted)
        client = self.client
        if client is not None:
            sock.wire().secure(client, host, self.names)


@handle
class SSLContext:
    def __init__(self, settings: Cell[Settings]) -> None:
        self.__settings: Cell[Settings] = settings

    @property
    def check_hostname(self) -> bool:
        return self.__settings.at().names

    @check_hostname.setter
    def check_hostname(self, value: bool) -> None:
        self.__settings.at().names = value
        if value and self.__settings.at().mode == CERT_NONE:
            self.verify_mode = CERT_REQUIRED

    @property
    def verify_mode(self) -> VerifyMode:
        return self.__settings.at().mode

    @verify_mode.setter
    def verify_mode(self, value: int) -> None:
        if value == CERT_NONE and self.__settings.at().names:
            raise ValueError("Cannot set verify_mode to CERT_NONE when check_hostname is enabled.")
        if value < 0 or value > 2:
            raise ValueError("invalid value for verify_mode")
        self.__settings.at().mode = VerifyMode(value)
        self.__settings.at().client = None

    def load_verify_locations(self, cafile: str | None = None, capath: str | None = None) -> None:
        if cafile is None and capath is None:
            raise TypeError("cafile, capath and cadata cannot be all omitted")
        self.__settings.at().trusted = cafile or capath or ""
        self.__settings.at().client = TlsClient(self.verify_mode != CERT_NONE, self.__settings.at().trusted)

    def wrap_socket(self, sock: inout[socket], *, server_hostname: str | None = None) -> socket:
        if sock.type != SOCK_STREAM:
            raise NotImplementedError("only stream sockets are supported")
        if self.check_hostname and not server_hostname:
            raise ValueError("check_hostname requires server_hostname")
        try:
            place_of(sock.fileno(), True)
        except OSError:
            raise NotImplementedError("typethon wraps a connected socket; connect it before `wrap_socket`") from None
        if sock.gettimeout() == 0.0:
            raise ValueError("do_handshake_on_connect should not be specified for non-blocking sockets")
        made = sock.handed()
        host = "" if server_hostname is None else host_checked(server_hostname)
        self.__settings.at().secure(made, host)
        return made


def host_checked(host: str) -> str:
    if not host:
        raise ValueError("server_hostname cannot be an empty string or start with a leading dot.")
    if not host.isascii():
        raise NotImplementedError("typethon names a host in ASCII only; write the host in its `xn--` form")
    labels = host.split(".")
    if any(len(label) > 63 or not label and at < len(labels) - 1 for at, label in enumerate(labels)):
        raise UnicodeError("encoding with 'idna' codec failed (UnicodeError: label empty or too long)")
    return host


def create_default_context(*, cafile: str | None = None, capath: str | None = None) -> SSLContext:
    made = SSLContext(cell(Settings("")))
    if cafile is not None or capath is not None:
        made.load_verify_locations(cafile, capath)
    return made


def _create_unverified_context() -> SSLContext:
    made = create_default_context()
    made.check_hostname = False
    made.verify_mode = CERT_NONE
    return made
