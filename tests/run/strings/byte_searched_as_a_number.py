NUL = 0


def split_frames(data: bytes) -> list[bytes]:
    frames = []
    at = 0
    while at < len(data):
        end = data.index(NUL, at)
        frames.append(data[at:end])
        at = end + 1
    return frames


def show_search(data: bytes, value: int) -> None:
    try:
        print(data.find(value), data.rfind(value), data.count(value), data.index(value), data.rindex(value, 0, 4))
    except ValueError as e:
        print(value, e)


def main() -> None:
    print(split_frames(b"ab\x00\x00cde\x00"))
    for value in (97, 255, 99, 256, -1):
        show_search(b"abca\xff", value)
    print(b"a,b,c".find(ord(","), 2), b"abc".find(10, None, None), b"\x01\x01".count(True))
    held = bytearray(b"a\x00b\x00")
    print(held.find(0), held.rfind(0), held.index(98), held.rindex(97), held.count(0), held.find(b"b"))


if __name__ == "__main__":
    main()
