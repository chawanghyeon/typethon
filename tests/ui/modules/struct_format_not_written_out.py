import struct


def size(fmt: str) -> int:
    return struct.calcsize(fmt)


def main() -> None:
    print(size("<I"))


if __name__ == "__main__":
    main()
