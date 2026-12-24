def doubled() -> int:
    return FIRST * 2


FIRST, SECOND = 3, doubled()


def main() -> None:
    print(FIRST, SECOND)


if __name__ == "__main__":
    main()
