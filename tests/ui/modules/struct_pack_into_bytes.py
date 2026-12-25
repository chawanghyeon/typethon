import struct


def main() -> None:
    header = bytes(4)
    struct.pack_into("<HH", header, 0, 1, 2)
    print(header)


if __name__ == "__main__":
    main()
