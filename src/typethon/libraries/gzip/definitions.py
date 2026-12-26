from __future__ import annotations

from typing import Final


class BadGzipFile(OSError):
    pass


class error(Exception):
    pass


class struct_error(Exception):
    pass


SYSTEM_BYTE: int = 0
STAMPED: int = 0
PYTHON: Final = 311


def compress(data: bytes, compresslevel: int = 9, *, mtime: int | None = None) -> bytes:
    if mtime is None:
        return stamped(data, compresslevel, ttw__native_fs_clock())
    return stamped(data, compresslevel, mtime)


def compress_plain(data: bytes, compresslevel: int = 9) -> bytes:
    return stamped(data, compresslevel, ttw__native_fs_clock() if STAMPED == 1 else 0)


def stamped(data: bytes, compresslevel: int, stamp: int) -> bytes:
    if stamp < 0 and PYTHON < 312:
        raise struct_error("argument out of range")
    if stamp < 0 or stamp >= 1 << 32:
        raise struct_error("'L' format requires 0 <= number <= 4294967295")
    if compresslevel < -1 or compresslevel > 9:
        raise error("Bad compression level")
    raw = ttw__native_fs_zlib_deflate(data, compresslevel, 31)
    when = bytes([stamp & 255, (stamp >> 8) & 255, (stamp >> 16) & 255, (stamp >> 24) & 255])
    system = raw[9:10] if stamp == 0 and SYSTEM_BYTE == 1 else b"\xff"
    return raw[:4] + when + raw[8:9] + system + raw[10:]


def decompress(data: bytes) -> bytes:
    out: list[bytes] = []
    rest = data
    while len(rest) > 0:
        if rest[:2] != b"\x1f\x8b":
            raise BadGzipFile(f"Not a gzipped file ({rest[:2]!r})")
        chunk = ttw__native_fs_zlib_inflate(rest, 31)
        status = ttw__native_fs_zlib_status()
        if status == -5:
            raise EOFError("Compressed file ended before the end-of-stream marker was reached")
        message = ttw__native_fs_zlib_message()
        if message == "incorrect data check":
            raise BadGzipFile("CRC check failed")
        if message == "incorrect length check":
            raise BadGzipFile("Incorrect length of data produced")
        if message == "unknown compression method":
            raise BadGzipFile("Unknown compression method")
        if status != 0:
            raise error(f"Error {status} while decompressing data: {message}")
        out.append(chunk)
        rest = rest[ttw__native_fs_zlib_used() :].lstrip(b"\x00")
    return b"".join(out)


__all__ = ["BadGzipFile", "compress", "decompress"]
