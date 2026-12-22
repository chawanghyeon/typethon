def first() -> int:
    return LATER[0]


FIRST = [first()]
LATER = [1, 2]


def main() -> None:
    print(FIRST, LATER)


if __name__ == "__main__":
    main()
