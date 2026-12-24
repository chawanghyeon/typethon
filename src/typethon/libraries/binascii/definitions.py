from __future__ import annotations

from typing import Final

DIGITS: Final = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
HEX_DIGITS: Final = b"0123456789abcdefABCDEF"
EXCESS_PADDING: int = 0
READS_ON: int = 0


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


def uneven(count: int) -> str:
    return f"Invalid base64-encoded string: number of data characters ({count}) cannot be 1 more than a multiple of 4"


def wrong_padding(count: int, pads: int, followed: bool) -> str:
    quad = count % 4
    if count == 0:
        return "Leading padding not allowed"
    if quad == 0 and EXCESS_PADDING == 1:
        return "Excess padding not allowed"
    if quad < 2:
        return uneven(count) if quad == 1 and READS_ON == 1 else ""
    if READS_ON == 1:
        return "Excess padding not allowed" if quad + pads > 4 else ""
    ended = quad + pads > 4 or (quad + pads == 4 and followed)
    return "Excess data after padding" if ended else ""


def wrong_tail(count: int, pads: int, tail: bytes) -> str:
    if len(tail.lstrip(DIGITS)) == len(tail):
        return "Only base64 data is allowed"
    if READS_ON == 1 and count % 4 + pads == 4:
        return "Excess data after padding"
    return "Discontinuous padding not allowed"


def unfinished(count: int, pads: int) -> str:
    quad = count % 4
    if quad == 1:
        return uneven(count)
    return "Incorrect padding" if quad > 1 and quad + pads < 4 else ""


def refuse(message: str) -> None:
    if message != "":
        raise Error(message)


def strict_digits(raw: bytes) -> bytes:
    rest = raw.lstrip(DIGITS)
    count = len(raw) - len(rest)
    tail = rest.lstrip(b"=")
    pads = len(rest) - len(tail)
    if pads > 0:
        refuse(wrong_padding(count, pads, len(tail) > 0))
    if len(tail) > 0:
        refuse(wrong_tail(count, pads, tail))
    refuse(unfinished(count, pads))
    return raw[:count]


def end_of_first(kept: bytes) -> int:
    at = 0
    count = 0
    pads = 0
    for part in kept.split(b"="):
        pads = pads + 1 if len(part) == 0 else 1
        count += len(part)
        at += len(part) + 1
        if count % 4 > 1 and count % 4 + pads >= 4:
            return at
    return len(kept)


def loose_digits(raw: bytes) -> bytes:
    kept = raw.translate(None, raw.translate(None, DIGITS + b"="))
    if READS_ON == 0:
        kept = kept[: end_of_first(kept)]
    digits = kept.translate(None, b"=")
    refuse(unfinished(len(digits), len(kept) - len(kept.rstrip(b"="))))
    return digits


def a2b_base64(data: str | bytes, /, *, strict_mode: bool = False) -> bytes:
    raw = ascii_bytes(data)
    digits = strict_digits(raw) if strict_mode else loose_digits(raw)
    return ttw__native_b64_decode(digits + b"=" * ((4 - len(digits) % 4) % 4), b"+/", False)


def crc32(data: bytes, crc: int = 0, /) -> int:
    return ttw__native_fs_zlib_crc32(data, crc)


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
