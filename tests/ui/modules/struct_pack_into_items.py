import struct


def main() -> None:
    header = bytearray(8)
    struct.pack_into("<HH", header, 0, 1)
    struct.pack_into("<H", header)
    print(header)


if __name__ == "__main__":
    main()
