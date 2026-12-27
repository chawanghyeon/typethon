import struct

DATA = bytes(range(1, 9))


def read(offset: int) -> None:
    try:
        print(struct.unpack_from("<I", DATA, offset))
    except struct.error as e:
        print(e)


def main() -> None:
    for offset in (-8, -4, -3, -1, 0, 5, 8, -9):
        read(offset)


if __name__ == "__main__":
    main()
