from __future__ import annotations

from typing import Final

HEX_DIGITS: Final = b"0123456789abcdefABCDEF"


class Error(ValueError):
    pass


class Incomplete(Exception):
    pass


def ascii_bytes(data: str | bytes) -> bytes:
    if isinstance(data, str):
        if not data.isascii():
            raise ValueError("string argument should contain only ASCII characters")
        return data.encode("ascii")
    return data


def separator(sep: str | bytes) -> int:
    if isinstance(sep, bytes):
        if len(sep) == 1:
            return sep[0]
    elif len(sep) == 1:
        if ord(sep) > 0xFF:
            raise ValueError("sep must be ASCII.")
        return ord(sep)
    raise ValueError("sep must be length 1.")


def hexlify(data: bytes, sep: str | bytes | None = None, bytes_per_sep: int = 1) -> bytes:
    if sep is None:
        return data.hex().encode("ascii")
    code = separator(sep)
    if code < 0x80:
        return data.hex(chr(code), bytes_per_sep).encode("ascii")
    return data.hex("-", bytes_per_sep).encode("ascii").replace(b"-", bytes([code]))


def b2a_hex(data: bytes, sep: str | bytes | None = None, bytes_per_sep: int = 1) -> bytes:
    return hexlify(data, sep, bytes_per_sep)


def unhexlify(hexstr: str | bytes, /) -> bytes:
    raw = ascii_bytes(hexstr)
    if len(raw) % 2 == 1:
        raise Error("Odd-length string")
    if len(raw.translate(None, HEX_DIGITS)) > 0:
        raise Error("Non-hexadecimal digit found")
    return bytes.fromhex(raw.decode("ascii"))


def a2b_hex(hexstr: str | bytes, /) -> bytes:
    return unhexlify(hexstr)


def b2a_base64(data: bytes, /, *, newline: bool = True) -> bytes:
    text = ttw__native_b64_encode(data, b"+/")
    return text + b"\n" if newline else text


def a2b_base64(data: str | bytes, /, *, strict_mode: bool = False) -> bytes:
    return ttw__native_b64_decode(ascii_bytes(data), b"+/", strict_mode)


def crc32(data: bytes, crc: int = 0, /) -> int:
    return ttw__native_fs_zlib_crc32(data, crc & 0xFFFFFFFF)


def crc_hqx(data: bytes, crc: int, /) -> int:
    total = crc & 0xFFFF
    for byte in data:
        mixed = (total >> 8) ^ byte
        mixed ^= mixed >> 4
        total = ((total << 8) ^ (mixed << 12) ^ (mixed << 5) ^ mixed) & 0xFFFF
    return total


__all__ = [
    "Error",
    "Incomplete",
    "a2b_base64",
    "a2b_hex",
    "b2a_base64",
    "b2a_hex",
    "crc32",
    "crc_hqx",
    "hexlify",
    "unhexlify",
]
