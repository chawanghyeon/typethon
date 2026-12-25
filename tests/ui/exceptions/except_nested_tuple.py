BAD_INPUT = (ValueError, KeyError)


def read(text: str) -> int:
    try:
        return int(text)
    except (BAD_INPUT, IndexError):
        return 0


def main() -> None:
    print(read("x"))


if __name__ == "__main__":
    main()
