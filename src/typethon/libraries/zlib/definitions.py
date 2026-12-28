from __future__ import annotations

MAX_WBITS = 15
DEFLATED = 8
DEF_MEM_LEVEL = 8
Z_NO_COMPRESSION = 0
Z_BEST_SPEED = 1
Z_BEST_COMPRESSION = 9
Z_DEFAULT_COMPRESSION = -1


class error(Exception):
    pass


def valid_deflate(wbits: int) -> bool:
    return (8 <= wbits and wbits <= 15) or (-15 <= wbits and wbits <= -9) or (25 <= wbits and wbits <= 31)


def valid_inflate(wbits: int) -> bool:
    plain = 8 <= wbits and wbits <= 15
    raw = -15 <= wbits and wbits <= -8
    wrapped = (24 <= wbits and wbits <= 31) or (40 <= wbits and wbits <= 47)
    return wbits in (0, 16, 32) or plain or raw or wrapped


def compress(data: bytes, /, level: int = -1, wbits: int = 15) -> bytes:
    if level < -1 or level > 9 or not valid_deflate(wbits):
        raise error("Bad compression level")
    return ttw__native_fs_zlib_deflate(data, level, wbits)


def decompress(data: bytes, /, wbits: int = 15, bufsize: int = 16384) -> bytes:
    if bufsize < 0:
        raise ValueError("bufsize must be non-negative")
    if not valid_inflate(wbits):
        raise error("Error -2 while preparing to decompress data: inconsistent stream state")
    out = ttw__native_fs_zlib_inflate(data, 0, wbits, -1)
    status = ttw__native_fs_zlib_status()
    if status != 0:
        message = ttw__native_fs_zlib_message()
        if message == "":
            raise error(f"Error {status} while decompressing data")
        raise error(f"Error {status} while decompressing data: {message}")
    return out


def crc32(data: bytes, value: int = 0, /) -> int:
    return ttw__native_fs_zlib_crc32(data, value & 0xFFFFFFFF)


def adler32(data: bytes, value: int = 1, /) -> int:
    return ttw__native_fs_zlib_adler32(data, value & 0xFFFFFFFF)


__all__ = [
    "DEFLATED",
    "DEF_MEM_LEVEL",
    "MAX_WBITS",
    "Z_BEST_COMPRESSION",
    "Z_BEST_SPEED",
    "Z_DEFAULT_COMPRESSION",
    "Z_NO_COMPRESSION",
    "adler32",
    "compress",
    "crc32",
    "decompress",
    "error",
]
