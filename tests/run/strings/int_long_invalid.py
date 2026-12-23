def shown(text: str, base: int) -> None:
    try:
        print(int(text, base))
    except ValueError as e:
        print(e)


def main() -> None:
    for text in [
        "12",
        "12345678901234567890abc",
        "-99999999999999999999 1",
        "11111111111111111111__1",
        "99999999999999999999_",
        "9223372036854775807",
        "-9223372036854775808",
    ]:
        try:
            print(int(text))
        except ValueError as e:
            print(e)
    shown("0999999999999999999999", 0)
    shown("0xffffffffffffffffffffg", 16)
    shown("1000000000000000000000000000000000000000000000000000000000000000000002", 2)


if __name__ == "__main__":
    main()
