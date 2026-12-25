from textwrap import wrap


def main() -> None:
    print(wrap("a b c", 3, expand_tab=False))


if __name__ == "__main__":
    main()
