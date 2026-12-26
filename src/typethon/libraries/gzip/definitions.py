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


def number(data: bytes) -> int:
    return sum(byte << (8 * at) for at, byte in enumerate(data))


def reach(data: bytes, at: int) -> int:
    if at > len(data):
        raise EOFError("Compressed file ended before the end-of-stream marker was reached")
    return at


def text_end(data: bytes, at: int) -> int:
    end = data.find(b"\x00", at)
    return len(data) if end < 0 else end + 1


def header_end(data: bytes) -> int:
    if data[:2] != b"\x1f\x8b":
        raise BadGzipFile(f"Not a gzipped file ({data[:2]!r})")
    at = reach(data, 10)
    if data[2] != 8:
        raise BadGzipFile("Unknown compression method")
    flags = data[3]
    if flags & 4 != 0:
        at = reach(data, at + 2)
        at = reach(data, at + number(data[at - 2 : at]))
    if flags & 8 != 0:
        at = text_end(data, at)
    if flags & 16 != 0:
        at = text_end(data, at)
    return reach(data, at + 2) if flags & 2 != 0 else at


def decompress(data: bytes) -> bytes:
    out: list[bytes] = []
    rest = data
    while len(rest) > 0:
        packed = rest[header_end(rest) :]
        chunk = ttw__native_fs_zlib_inflate(packed, 0, -15, -1)
        status = ttw__native_fs_zlib_status()
        if status != 0 and status != -5:
            raise error(f"Error {status} while decompressing data: {ttw__native_fs_zlib_message()}")
        tail = packed[ttw__native_fs_zlib_used() :]
        reach(tail, 8 if status == 0 else len(tail) + 1)
        if number(tail[:4]) != ttw__native_fs_zlib_crc32(chunk, 0):
            raise BadGzipFile("CRC check failed")
        if number(tail[4:8]) != len(chunk) & 0xFFFFFFFF:
            raise BadGzipFile("Incorrect length of data produced")
        out.append(chunk)
        rest = tail[8:].lstrip(b"\x00")
    return b"".join(out)


__all__ = ["BadGzipFile", "compress", "decompress"]
