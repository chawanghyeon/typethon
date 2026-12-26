TEXTS = (
    "0",
    "00 1",
    "0 0",
    "00 0 ",
    "0가\x1f",
    "0g가",
    "zz가",
    "00 가",
    "0g",
    " 0a\x0bff ",
    "0a\x1f",
    "",
    "가",
    "00é00é",
)


def main() -> None:
    for text in TEXTS:
        try:
            print(ascii(text), bytes.fromhex(text))
        except ValueError as e:
            print(ascii(text), e)


if __name__ == "__main__":
    main()
