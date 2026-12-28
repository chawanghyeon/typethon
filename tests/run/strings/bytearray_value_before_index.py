def store(size: int, at: int, value: int) -> None:
    buf = bytearray(size)
    try:
        buf[at] = value
        print(buf)
    except ValueError as e:
        print(at, value, "ValueError", e)
    except IndexError as e:
        print(at, value, "IndexError", e)


def main() -> None:
    store(3, 1, 65)
    store(3, 1, 256)
    store(3, 10, 65)
    store(3, 10, 300)
    store(3, -9, -1)
    store(0, 0, 1000)


if __name__ == "__main__":
    main()
