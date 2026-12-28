def kind(text: str, base: int) -> str:
    try:
        return str(int(text, base))
    except ValueError as e:
        return str(e)[:170]


def main() -> None:
    print("at the limit", kind("0" * 4300, 10))
    print("above it", kind("0" * 4301, 10))
    print("signed", kind("-" + "0" * 4300, 10), kind("-" + "0" * 4301, 10))
    print("split", kind("0_" * 4299 + "7", 10))
    print("zeros first", kind("0" * 5000 + "7", 10))
    print("binary bases", kind("0" * 5000, 16), kind("0" * 5000 + "11", 2))
    print("base three", kind("0" * 5000, 3))
    print("invalid after it", kind("0" * 4301 + "x", 10))
    print("invalid within it", kind("0" * 4301 + "_", 10)[:30], kind("0" * 4300 + "x", 10)[:30])
    print("too large", kind("9" * 4301, 10))


if __name__ == "__main__":
    main()
