import codecs
import gzip
import io
import struct
import sys
import tarfile
import zipfile
import zlib
from collections.abc import Callable

from lines import given_lines, told


def read_gzip(data: bytes) -> str:
    return repr(gzip.decompress(data))


def read_zlib(data: bytes) -> str:
    return repr(zlib.decompress(data))


def read_zip(data: bytes) -> str:
    found: list[tuple[str, bytes]] = []
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for name in archive.namelist():
            found.append((name, archive.read(name)))
    return repr(found)


def read_tar(data: bytes) -> str:
    found: list[tuple[str, int, int]] = []
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for member in archive.getmembers():
            found.append((member.name, member.size, member.mode))
    return repr(found)


def read_record(data: bytes) -> str:
    return repr(struct.unpack("<hIq3s?d", data))


def read_short(data: bytes) -> str:
    return repr(struct.unpack_from(">Bf2H", data, 1))


def read_utf_8(data: bytes) -> str:
    return repr(data.decode()) + repr(data.decode("utf-8-sig", "replace"))


def read_replaced(data: bytes) -> str:
    return repr([data.decode("utf-8", "replace"), data.decode("utf-8", "ignore"), data.decode("ascii", "replace")])


def read_utf_16(data: bytes) -> str:
    return repr(data.decode("utf-16"))


def read_cp1252(data: bytes) -> str:
    return repr(data.decode("cp1252"))


def read_pieces(data: bytes) -> str:
    decoder = codecs.getincrementaldecoder("utf-8")()
    found = [decoder.decode(data[i : i + 3]) for i in range(0, len(data), 3)]
    return repr([*found, decoder.decode(b"", True)])


READERS: dict[str, Callable[[bytes], str]] = {
    "gzip": read_gzip,
    "zlib": read_zlib,
    "zip": read_zip,
    "tar": read_tar,
    "record": read_record,
    "short": read_short,
    "utf_8": read_utf_8,
    "replaced": read_replaced,
    "utf_16": read_utf_16,
    "cp1252": read_cp1252,
    "pieces": read_pieces,
}


def main() -> None:
    for kind, data in given_lines(sys.argv[1]):
        told(kind, READERS[kind], data)


if __name__ == "__main__":
    main()
