def grouped(data: bytes) -> None:
    for size in [0, 1, 2, 3, 4, 5, 6, 100, -1, -2, -3, -4, -5, -6, -100]:
        print(size, data.hex(":", size), data.hex(b"-", bytes_per_sep=size))


def main() -> None:
    data = bytes([0, 17, 171, 205, 255])
    print(data.hex(), data.hex(" "), data.hex(sep="_"), data.hex(bytes_per_sep=2, sep="."))
    grouped(data)
    grouped(b"")
    grouped(b"a")
    separators = ["", "ab", "é", "é1"]
    for sep in separators:
        try:
            print(data.hex(sep))
        except ValueError as e:
            print(e)
    raw = [b"", b"ab", b"\xff"]
    for mark in raw:
        try:
            print(data.hex(mark))
        except ValueError as e:
            print(e)
    try:
        print(data.hex(" ", 2**31))
    except OverflowError as e:
        print(e)
    print(ord(b"A"), ord(b"\xff"), ord("é"), [ord(data[i : i + 1]) for i in range(len(data))])
    for wrong in [b"", b"ab"]:
        try:
            print(ord(wrong))
        except TypeError as e:
            print(e)


if __name__ == "__main__":
    main()
