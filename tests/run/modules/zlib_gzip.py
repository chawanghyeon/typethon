import gzip
import zlib

TEXT = b"hello hello hello hello, typethon " * 40


def checksums() -> None:
    print(zlib.crc32(b""), zlib.crc32(b"hello"), zlib.crc32(b"world", zlib.crc32(b"hello ")))
    print(zlib.adler32(b""), zlib.adler32(b"hello"), zlib.adler32(b"world", zlib.adler32(b"hello ")))


def zlib_round() -> None:
    for level in [-1, 0, 1, 6, 9]:
        packed = zlib.compress(TEXT, level)
        print(level, zlib.decompress(packed) == TEXT, packed[:2] == zlib.compress(TEXT, level)[:2])
    print(zlib.compress(b"hello hello hello"), zlib.compress(b"", 9), zlib.decompress(zlib.compress(b"")))
    print(zlib.compress(TEXT) == zlib.compress(TEXT, 6), len(zlib.compress(TEXT, 9)) < len(TEXT))
    try:
        zlib.compress(b"x", 10)
    except zlib.error as e:
        print(e)
    try:
        zlib.decompress(b"not zlib data")
    except zlib.error as e:
        print(e)
    try:
        zlib.decompress(zlib.compress(TEXT)[:-4])
    except zlib.error as e:
        print(e)


def gzip_round() -> None:
    packed = gzip.compress(TEXT, 9, mtime=0)
    print(packed[:4], packed[8:10], gzip.decompress(packed) == TEXT)
    print(packed == gzip.compress(TEXT, 9, mtime=0), gzip.decompress(packed + packed) == TEXT + TEXT)
    print(gzip.decompress(b""), gzip.decompress(gzip.compress(b"")))
    try:
        gzip.decompress(b"plain text")
    except gzip.BadGzipFile as e:
        print(e)
    try:
        gzip.decompress(packed[:20])
    except EOFError as e:
        print(e)


def main() -> None:
    checksums()
    zlib_round()
    gzip_round()


if __name__ == "__main__":
    main()
