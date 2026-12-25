from __future__ import annotations

from typing import Final, Self

from typethon import inout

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
