def parts(names: list[str]) -> bytes:
    return b", ".join(name.encode() for name in names if name)


def main() -> None:
    names = ["a", "", "b\u00e9"]
    print(parts(names), parts([]))
    print(b"".join(bytes([n]) + mark for n in range(65, 68) for mark in (b"-", b"+")))


if __name__ == "__main__":
    main()
