import struct


def main() -> None:
    print(struct.calcsize("P"), struct.calcsize("@iP"), struct.calcsize("2P"))
    data = struct.pack("P", 4096)
    print(data.hex(), struct.unpack("P", data))
    for number in (0, 1, 9223372036854775807, -1, -9223372036854775807):
        print(number, struct.pack("P", number).hex())
    mixed = struct.pack("@iP", -7, 81985529216486895)
    print(mixed.hex(), struct.unpack("@iP", mixed))
    buf = bytearray(16)
    struct.pack_into("2P", buf, 0, 258, 772)
    print(buf.hex(), struct.unpack_from("P", bytes(buf), 8))


if __name__ == "__main__":
    main()
