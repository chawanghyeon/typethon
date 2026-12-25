def size(head: bytes) -> tuple[int, int]:
    if head[:1] == b"1":
        import struct

        w, h = struct.unpack(">HH", head[1:5])
        return w, h
    if head[:1] == b"2":
        import struct

        return struct.unpack(">H", head[1:3])[0], 0
    return 0, 0


def main() -> None:
    print(size(b"1\x00\x01\x00\x02"), size(b"2\x00\x05"), size(b""))


if __name__ == "__main__":
    main()
