from textwrap import wrap


def main() -> None:
    print(wrap("a b c", 3, expand_tabs=False))


if __name__ == "__main__":
    main()
