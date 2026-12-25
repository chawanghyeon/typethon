from __future__ import annotations

from typing import Final, Self

from typethon import inout
from typethon.libraries.socket.definitions import SOCK_STREAM, socket

CERT_NONE: Final = 0
CERT_OPTIONAL: Final = 1
CERT_REQUIRED: Final = 2


class SSLError(OSError):
    pass


class SSLCertVerificationError(SSLError):
    pass


class SSLContext:
    def __init__(self) -> None:
        self.names: bool = True
        self.mode: int = CERT_REQUIRED

    @property
    def check_hostname(self) -> bool:
        return self.names

    @check_hostname.setter
    def check_hostname(self: inout[Self], value: bool) -> None:
        self.names = value
        if value and self.mode == CERT_NONE:
            self.mode = CERT_REQUIRED

    @property
    def verify_mode(self) -> int:
        return self.mode

    @verify_mode.setter
    def verify_mode(self: inout[Self], value: int) -> None:
        if value == CERT_NONE and self.names:
            raise ValueError("Cannot set verify_mode to CERT_NONE when check_hostname is enabled.")
        self.mode = value

    def wrap_socket(self, sock: socket, *, server_hostname: str | None = None) -> socket:
        if sock.kind != SOCK_STREAM:
            raise NotImplementedError("only stream sockets are supported")
        host = "" if server_hostname is None else server_hostname
        if self.names and host == "":
            raise ValueError("check_hostname requires server_hostname")
        try:
            ttw__native_socket_where(sock.number, True)
        except OSError:
            raise NotImplementedError("typethon wraps a connected socket; connect it before `wrap_socket`") from None
        wrapped = socket(number=ttw__native_socket_share(sock.number))
        sock.close()
        if wrapped.gettimeout() == 0.0:
            raise ValueError("do_handshake_on_connect should not be specified for non-blocking sockets")
        handshake(wrapped.number, host, self.mode != CERT_NONE, self.names)
        return wrapped


def handshake(number: int, host: str, chain: bool, names: bool) -> None:
    text = ttw__native_socket_secure(number, host, chain, names)
    if "CERTIFICATE_VERIFY_FAILED" in text:
        raise SSLCertVerificationError(text)
    if text != "":
        raise SSLError(text)


def create_default_context() -> SSLContext:
    return SSLContext()


def unverified_context() -> SSLContext:
    context = SSLContext()
    context.check_hostname = False
    context.verify_mode = CERT_NONE
    return context


__all__ = [
    "CERT_NONE",
    "CERT_OPTIONAL",
    "CERT_REQUIRED",
    "SSLCertVerificationError",
    "SSLContext",
    "SSLError",
    "create_default_context",
]
