import gzip
import zlib


def main() -> None:
    whole = {15: zlib.compress(b"hello"), 31: gzip.compress(b"hello", mtime=0), -15: zlib.compress(b"hello", wbits=-15)}
    for made, data in whole.items():
        for wbits in (-16, -15, -8, -7, 0, 7, 8, 15, 16, 17, 23, 24, 31, 32, 33, 39, 40, 47, 48):
            try:
                print(made, wbits, zlib.decompress(data, wbits))
            except zlib.error as e:
                print(made, wbits, str(e)[:9])


if __name__ == "__main__":
    main()
