def turned() -> bytearray:
    buf = bytearray(b"abcd")
    buf.reverse()
    return buf


def one_byte(value: int) -> bytearray:
    buf = bytearray(b"q")
    buf.reverse()
    buf[0] = value
    return buf


def main() -> None:
    for _ in range(2):
        print(turned())
    kept = b"xyz"
    other = bytearray(kept)
    other.reverse()
    print(other, kept)
    for value in (65, 66):
        print(one_byte(value), b"q")
    cut = bytearray(b"head and tail")
    del cut[4:]
    cut.reverse()
    print(cut, b"head and tail")


if __name__ == "__main__":
    main()
