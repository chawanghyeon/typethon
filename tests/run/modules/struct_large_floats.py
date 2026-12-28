import struct


def native(x: float) -> str:
    try:
        return struct.pack("f", x).hex()
    except OverflowError as e:
        return f"OverflowError {e}"


def standard(x: float) -> str:
    try:
        return struct.pack("=f", x).hex()
    except OverflowError as e:
        return f"OverflowError {e}"


def main() -> None:
    for x in (1.5, 1e38, 1e39, -1e300, float("inf")):
        print(x, native(x), standard(x), struct.pack("d", x).hex())
    buf = bytearray(b"\xaa" * 8)
    try:
        struct.pack_into("@hf", buf, 0, 1, 1e300)
        print(buf[4:].hex())
    except OverflowError as e:
        print("OverflowError", e)


if __name__ == "__main__":
    main()
