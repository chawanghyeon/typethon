def int_attributes() -> None:
    for n in [0, 1, -1, 5, 255, 256, -256, 2**62, -(2**62), 9223372036854775807, -9223372036854775807]:
        print(n, n.bit_length(), n.bit_count(), n.real, n.imag, n.numerator, n.denominator, n.conjugate())
    print((10).bit_length(), (-7).bit_count(), (5).as_integer_ratio(), (-3).as_integer_ratio())


def int_bytes() -> None:
    print((258).to_bytes(2, "big"), (258).to_bytes(2, "little"), (0).to_bytes(0, "big"), (255).to_bytes(1, "big"))
    print(
        (-2).to_bytes(2, "big", signed=True),
        (-129).to_bytes(2, "little", signed=True),
        (127).to_bytes(3, "big", signed=True),
    )
    print(
        (258).to_bytes(2),
        int.from_bytes(b"\x01\x02"),
        int.from_bytes(b"\x01\x02", "big"),
        int.from_bytes(b"\x01\x02", "little"),
        int.from_bytes(b"", "big"),
    )
    print(
        int.from_bytes(b"\xff\xfe", "big", signed=True),
        int.from_bytes(b"\xff\xfe", "big"),
        int.from_bytes(b"\x80", "little", signed=True),
    )
    blobs = [b"\x00\x00\x00\x00\x00\x00\x00\x07", b"\xff\xff\xff\xff\xff\xff\xff\xff"]
    for blob in blobs:
        print(int.from_bytes(blob, "big", signed=True), int.from_bytes(blob, "little", signed=True))
    try:
        print((256).to_bytes(1, "big"))
    except OverflowError as e:
        print("OverflowError:", e)
    try:
        print((-1).to_bytes(2, "big"))
    except OverflowError as e:
        print("OverflowError:", e)


def float_methods() -> None:
    for x in [0.0, -0.0, 1.5, -2.0, 0.1, 1e300, 5e-324, 2.0**-1022, 3.0, float("inf"), float("-inf"), float("nan")]:
        print(x.is_integer(), x.hex(), x.real, x.imag, x.conjugate())  # type: ignore
    print((0.5).as_integer_ratio(), (0.1).as_integer_ratio(), (-3.0).as_integer_ratio(), (2.0**-30).as_integer_ratio())
    print(
        float.fromhex("0x1.8p1"),
        float.fromhex("-0x1p-2"),
        float.fromhex("  0X1.FFFFFFFFFFFFFP+1023 "),
        float.fromhex("inf"),
    )
    print(float.fromhex("0x.8"), float.fromhex("0x1p-1074"), float.fromhex("0x0.0"), float.fromhex("1.0"))
    for bad in ["", "0x", "zz", "0x1p"]:
        try:
            print(float.fromhex(bad))
        except ValueError as e:
            print("ValueError:", e)
    try:
        print(float.fromhex("0x1p99999"))
    except OverflowError as e:
        print("OverflowError:", e)


def float_errors() -> None:
    try:
        print(float("nan").as_integer_ratio())
    except ValueError as e:
        print("ValueError:", e)
    try:
        print(float("inf").as_integer_ratio())
    except OverflowError as e:
        print("OverflowError:", e)


def hashes() -> None:
    print(
        hash(0),
        hash(1),
        hash(-1),
        hash(-2),
        hash(2**61 - 1),
        hash(2**62),
        hash(9223372036854775807),
        hash(-9223372036854775807 - 1),
        hash(True),
    )
    print(hash(0.0), hash(1.5), hash(-0.5), hash(2.0), hash(1e300), hash(float("inf")), hash(float("-inf")), hash(0.1))


def main() -> None:
    int_attributes()
    int_bytes()
    float_methods()
    float_errors()
    hashes()


if __name__ == "__main__":
    main()
