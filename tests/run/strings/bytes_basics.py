def describe(b: bytes) -> None:
    print(b, len(b), b[0], b[-1], b[1:3], b[::-1], b[::2], b[5:], b[:0])


def total(b: bytes) -> int:
    n = 0
    for x in b:
        n += x
    return n


def main() -> None:
    a = b"hello\x00\xff\n'"
    describe(a)
    print(repr(a), str(b'say "hi"'), f"{a} and {b'q'}")
    c = a + b"!"
    c += b"?"
    print(c, c * 2, 2 * b"ab", b"ab" * 0, b"ab" < b"b", b"ab" == b"ab", b"a" != b"a", b"b" >= b"a")
    print(104 in a, 7 in a, b"ll" in a, b"zz" not in a, b"" in a, 255 not in a)
    print(bytes(3), bytes([1, 2, 255]), bytes(a), a.hex(), bytes.fromhex("0a ff 7F"))
    print(total(a), total(b""), len(b""), bool(b""), bool(a))
    x = a
    y = a[1:]
    print(x == a, y == a, y < a)
    for i in range(len(b"abc")):
        print(b"abc"[i])


if __name__ == "__main__":
    main()
