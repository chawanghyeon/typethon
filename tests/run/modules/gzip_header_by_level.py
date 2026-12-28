import gzip


def main() -> None:
    data = b"hello " * 20
    for level in [0, 1, 2, 6, 9]:
        for mtime in [0, 1, 1700000000]:
            packed = gzip.compress(data, level, mtime=mtime)
            print(level, packed[:9], gzip.decompress(packed) == data)
        packed = gzip.compress(data, compresslevel=level)
        print(packed[8:9], gzip.decompress(packed) == data)


if __name__ == "__main__":
    main()
