from typing import Self

from _digests import Octets, octets
from _flows import Flow, adler32, crc32, error, failed, flow_version, packing, unpacking
from typethon import inout, own

__all__ = [
    "DEFLATED",
    "DEF_BUF_SIZE",
    "DEF_MEM_LEVEL",
    "MAX_WBITS",
    "ZLIB_RUNTIME_VERSION",
    "ZLIB_VERSION",
    "Z_BEST_COMPRESSION",
    "Z_BEST_SPEED",
    "Z_BLOCK",
    "Z_DEFAULT_COMPRESSION",
    "Z_DEFAULT_STRATEGY",
    "Z_FILTERED",
    "Z_FINISH",
    "Z_FIXED",
    "Z_FULL_FLUSH",
    "Z_HUFFMAN_ONLY",
    "Z_NO_COMPRESSION",
    "Z_NO_FLUSH",
    "Z_PARTIAL_FLUSH",
    "Z_RLE",
    "Z_SYNC_FLUSH",
    "Z_TREES",
    "adler32",
    "compress",
    "compressobj",
    "crc32",
    "decompress",
    "decompressobj",
    "error",
]

MAX_WBITS = 15
DEFLATED = 8
DEF_MEM_LEVEL = 8
DEF_BUF_SIZE = 16384
Z_NO_COMPRESSION = 0
Z_BEST_SPEED = 1
Z_BEST_COMPRESSION = 9
Z_DEFAULT_COMPRESSION = -1
Z_DEFAULT_STRATEGY = 0
Z_FILTERED = 1
Z_HUFFMAN_ONLY = 2
Z_RLE = 3
Z_FIXED = 4
Z_NO_FLUSH = 0
Z_PARTIAL_FLUSH = 1
Z_SYNC_FLUSH = 2
Z_FULL_FLUSH = 3
Z_FINISH = 4
Z_BLOCK = 5
Z_TREES = 6


@property
def ZLIB_VERSION() -> str:
    return flow_version()


@property
def ZLIB_RUNTIME_VERSION() -> str:
    return flow_version()


def compress(data: Octets, /, level: int = -1, wbits: int = 15) -> bytes:
    flow = packing(level, wbits, 8, 0, "Bad compression level")
    return flow.step(octets(data), Z_FINISH, -1)


def decompress(data: Octets, /, wbits: int = 15, bufsize: int = 16384) -> bytes:
    if bufsize < 0:
        raise ValueError("bufsize must be non-negative")
    flow = unpacking(wbits, "whole")
    made = flow.step(octets(data), Z_SYNC_FLUSH, -1)
    status = flow.status
    if status == 1:
        return made
    if status == 2:
        raise error("Error 2 while decompressing data")
    raise failed(-5, "", "while decompressing data") if status in (0, -5) else flow.wrong("while decompressing data")


class Compress:
    def __init__(self, flow: own[Flow]) -> None:
        self.__flow: Flow = flow

    @inner
    def __ran(self: inout[Self], data: bytes, flush: int, doing: str) -> bytes:
        made = self.__flow.step(data, flush, -1)
        if self.__flow.status not in (0, 1, -5):
            raise self.__flow.wrong(doing)
        return made

    def compress(self: inout[Self], data: Octets, /) -> bytes:
        return self.__ran(octets(data), Z_NO_FLUSH, "while compressing data")

    def flush(self: inout[Self], mode: int = Z_FINISH, /) -> bytes:
        return b"" if mode == Z_NO_FLUSH else self.__ran(b"", mode, "while flushing")

    def copy(self) -> Compress:
        flow = packing(-1, 15, 8, 0, "")
        flow.taken(self.__flow)
        if flow.spot == 0:
            raise ValueError("Inconsistent stream state")
        return Compress(flow)


class Decompress:
    def __init__(self, flow: own[Flow], zdict: bytes) -> None:
        self.__flow: Flow = flow
        self.__zdict: bytes = zdict
        self.__unused: bytes = b""
        self.__tail: bytes = b""
        self.__is_done: bool = False

    @property
    def unused_data(self) -> bytes:
        return self.__unused

    @property
    def unconsumed_tail(self) -> bytes:
        return self.__tail

    @property
    def eof(self) -> bool:
        return self.__is_done

    @inner
    def __ran(self: inout[Self], data: bytes, most: int, doing: str) -> bytes:
        if self.__is_done:
            self.__unused += data
            return b""
        made = self.__flow.step(data, Z_SYNC_FLUSH, most)
        rest = data
        if self.__flow.status == 2 and len(self.__zdict) > 0:
            rest = data[len(data) - self.__flow.left :]
            if self.__flow.words(self.__zdict) != 0:
                raise failed(-3, "", "while setting zdict")
            made = self.__flow.step(rest, Z_SYNC_FLUSH, most)
        status = self.__flow.status
        left = rest[len(rest) - self.__flow.left :]
        if status == 1:
            self.__is_done = True
            self.__unused = left
            self.__tail = b""
        elif status in (0, -5):
            self.__tail = left
        elif status == 2:
            raise error(f"Error 2 {doing}")
        else:
            raise self.__flow.wrong(doing)
        return made

    def decompress(self: inout[Self], data: Octets, /, max_length: int = 0) -> bytes:
        if max_length < 0:
            raise ValueError("max_length must be non-negative")
        return self.__ran(octets(data), -1 if max_length == 0 else max_length, "while decompressing data")

    def flush(self: inout[Self], length: int = 16384, /) -> bytes:
        if length <= 0:
            raise ValueError("length must be greater than zero")
        rest = self.__tail
        return b"" if self.__is_done else self.__ran(rest, -1, "while decompressing data")

    def copy(self) -> Decompress:
        flow = unpacking(15, "")
        flow.taken(self.__flow)
        if flow.spot == 0:
            raise ValueError("Inconsistent stream state")
        made = Decompress(flow, self.__zdict)
        made.__unused = self.__unused
        made.__tail = self.__tail
        made.__is_done = self.__is_done
        return made


def compressobj(
    level: int = -1,
    method: int = DEFLATED,
    wbits: int = MAX_WBITS,
    memLevel: int = DEF_MEM_LEVEL,
    strategy: int = Z_DEFAULT_STRATEGY,
    zdict: Octets | None = None,
) -> Compress:
    if method != DEFLATED:
        raise ValueError("Invalid initialization option")
    flow = packing(level, wbits, memLevel, strategy, "")
    if zdict is not None and flow.words(octets(zdict)) != 0:
        raise ValueError("Invalid dictionary")
    return Compress(flow)


def decompressobj(wbits: int = MAX_WBITS, zdict: Octets = b"") -> Decompress:
    flow = unpacking(wbits, "")
    words = octets(zdict)
    if wbits < 0 and len(words) > 0 and flow.words(words) != 0:
        raise ValueError("Invalid dictionary")
    return Decompress(flow, words)
