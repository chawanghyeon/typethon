def main() -> None:
    n = 258
    order = "big"
    print(n.to_bytes(2, order))
    print(n.to_bytes(2, "middle"))
    print(n.to_bytes(length=2, byteorder="big", signed=1))
    print(n.bit_length(1))
    print(int.from_bytes(b"\x01", order))
    print(int.from_bytes("1", "big"))
    print(int.nothing(1))
    print((1.5).hex(2))
    print(float.fromhex(1))
    print(float.maker("1"))
    print(n.no_such())
    print(str.upper("a"))
    print(hash("text"), hash([1]))


if __name__ == "__main__":
    main()
