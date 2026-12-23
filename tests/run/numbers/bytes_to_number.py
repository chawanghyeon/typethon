def whole(raw: bytes) -> None:
    try:
        print(int(raw))
    except ValueError as e:
        print(e)


def based(raw: bytes, base: int) -> None:
    try:
        print(int(raw, base))
    except ValueError as e:
        print(e)


def real(raw: bytes) -> None:
    try:
        print(float(raw))
    except ValueError as e:
        print(e)


def main() -> None:
    for raw in [b" 12\r\n", b"-7", b"+1_000", b"\t\x0b\x0c42 ", b"9223372036854775807", b"0012"]:
        whole(raw)
    for raw in [b"x", b"", b"  ", b"1 2", b"1_", b"\x1c5", b"5\x00", b"\xd9\xa1", b"\xff", b"it's", b"1.5"]:
        whole(raw)
        real(raw)
    whole(b"z" * 300)
    based(b"ff", 16)
    based(b" 0x1F\n", 0)
    based(b"0b101", 2)
    based(b"012", 0)
    based(b"9", 8)
    based(b"\xff", 40)
    for raw in [b" 1.5\n", b"-2e3", b"1_0.2_5", b"inf", b"-NaN", b".5", b"5."]:
        real(raw)
    header = b"Content-Length: 42\r\n"
    print(int(header.split(b":")[1]) + 1, float(b"0.25") * 2)


if __name__ == "__main__":
    main()
