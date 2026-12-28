import binascii
import zlib


def main() -> None:
    for start in (0, 1, 4294967295, -1, 4294967296, 4294967301, -(1 << 40)):
        print(start, binascii.crc32(b"abc", start), zlib.crc32(b"abc", start), zlib.adler32(b"abc", start))
        print(start, binascii.crc_hqx(b"abc", start))


if __name__ == "__main__":
    main()
