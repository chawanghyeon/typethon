import locale


def main() -> None:
    print(locale.setlocale(locale.LC_ALL))
    print(locale.format_string("%d", 1000, grouping=True))


if __name__ == "__main__":
    main()
