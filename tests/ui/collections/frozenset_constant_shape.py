LETTERS = frozenset(chr(c) for c in range(97, 100))
SIZE = len(frozenset({1, 2}))


def main() -> None:
    print(LETTERS, SIZE)


if __name__ == "__main__":
    main()
