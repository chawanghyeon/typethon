def indexes(b: bytes, n: int) -> None:
    try:
        print(b[n])
    except IndexError as e:
        print("IndexError", e)
    try:
        print(b[-n])
    except IndexError as e:
        print("IndexError", e)
    try:
        print(b[:: -n + n])
    except ValueError as e:
        print("ValueError", e)


def values(b: bytes, n: int) -> None:
    try:
        print(300 in b)
    except ValueError as e:
        print("ValueError", e)
    try:
        print(bytes([1, 256]))
    except ValueError as e:
        print("ValueError", e)
    try:
        print(bytes(-n))
    except ValueError as e:
        print("ValueError", e)
    try:
        print(bytes.fromhex("0g"))
    except ValueError as e:
        print("ValueError", e)
    try:
        print(b.split(b""))
    except ValueError as e:
        print("ValueError", e)


def keys() -> None:
    d = {b"k": 1}
    try:
        print(d[b"x'y"])
    except KeyError as e:
        print("KeyError", e)
    try:
        print(d[b"\x00\xff"])
    except LookupError as e:
        print("LookupError", e)


def main() -> None:
    b = b"abc"
    n = 5
    indexes(b, n)
    values(b, n)
    keys()
    print(b[n:], b[:n], b[-n:], b[1:n])


if __name__ == "__main__":
    main()
