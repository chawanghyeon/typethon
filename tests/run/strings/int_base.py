def parse(text: str, base: int) -> str:
    try:
        return str(int(text, base))
    except ValueError as e:
        return f"ValueError: {e}"


def main() -> None:
    print(int("ff", 16), int("0xFF", 16), int(" -0b101 ", 2), int("0o17", 8), int("z", 36), int("0x_1f", 16))
    print(int("0b1", 16), int("10", 0), int("0x10", 0), int("0o10", 0), int("0B11", 0), int("0_0", 0))
    print(int("1_0", 7), int("0x01", 0), int("00", 0), int(chr(0x661) + chr(0x660), 16), int("12", 10))
    print(int("7fffffffffffffff", 16), int("-8000000000000000", 16))
    cases = [("", 16), ("0x", 16), ("010", 0), ("0x10", 10), ("12", 2), ("g", 16), ("1__0", 8), ("_1", 2)]
    cases += [("0x_", 16), ("1_", 16), ("10", 1), ("10", 37), ("10", -1), ("0b2", 0), ("--1", 16), ("ab cd", 16)]
    cases.append(("0_7", 0))
    for text, base in cases:
        print(parse(text, base))


if __name__ == "__main__":
    main()
