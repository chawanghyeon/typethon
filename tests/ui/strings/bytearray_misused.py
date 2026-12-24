from typethon import inout


def size(data: bytes) -> int:
    return len(data)


def doubled(buf: bytearray) -> None:
    buf.append(1)


def both(a: inout[bytearray], b: bytearray) -> None:
    a.extend(b)


def main() -> None:
    buf = bytearray(b"abc")
    print(size(buf))


def aliased() -> None:
    buf = bytearray(b"abc")
    for byte in buf:
        buf.append(byte)


def given_twice() -> None:
    buf = bytearray(b"abc")
    both(buf, buf)
    other = buf
    print(buf, other)


if __name__ == "__main__":
    main()
