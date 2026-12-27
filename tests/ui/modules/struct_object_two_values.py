import struct


def packed(little: bool) -> bytes:
    if little:
        head = struct.Struct("<I")
    else:
        head = struct.Struct(">I")
    return head.pack(1)


def main() -> None:
    print(packed(True), packed(False))


if __name__ == "__main__":
    main()
