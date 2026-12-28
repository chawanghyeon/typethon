def packed(value: int, size: int, signed: bool) -> str:
    try:
        return repr(value.to_bytes(size, "big", signed=signed))
    except OverflowError as e:
        return f"OverflowError {e}"


def main() -> None:
    for value in [0, -1, 1, -2]:
        print(value, packed(value, 0, True), packed(value, 1, True))
    print(packed(0, 0, False), packed(1, 0, False), packed(255, 1, False), packed(256, 1, False))
    print(packed(127, 1, True), packed(128, 1, True), packed(-128, 1, True), packed(-129, 1, True))
    print(packed(-9223372036854775808, 8, True), packed(-9223372036854775808, 7, True))


if __name__ == "__main__":
    main()
