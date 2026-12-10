def describe(x: int | str) -> str:
    if isinstance(x, float):
        return "float"
    return "other"


def plain(x: int) -> str:
    if isinstance(x, int):
        return "int"
    return "other"


def main() -> None:
    print(describe(1), plain(2))


if __name__ == "__main__":
    main()
