import struct

fmt = "<HH"


def width(fmt: str) -> int:
    return struct.calcsize(fmt)


def main() -> None:
    print(struct.calcsize(fmt))
    print(width("<Q"), width("<B"))


if __name__ == "__main__":
    main()
