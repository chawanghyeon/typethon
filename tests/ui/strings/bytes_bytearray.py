def main() -> None:
    buffer = bytearray(b"abc")
    print(buffer)


def helper(x: bytearray) -> None:
    print(x)


if __name__ == "__main__":
    main()
