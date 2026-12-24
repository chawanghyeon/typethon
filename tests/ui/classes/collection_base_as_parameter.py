from collections.abc import MutableMapping


def fill(table: MutableMapping[str, int]) -> None:
    table["a"] = 1


def main() -> None:
    table: dict[str, int] = {}
    fill(table)
    print(table)


if __name__ == "__main__":
    main()
