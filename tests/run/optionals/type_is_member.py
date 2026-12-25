def kind(value: int | str | None) -> str:
    if type(value) is str:
        return value.upper()
    if type(value) is not int:
        return "none"
    return str(value + 1)


def count(value: int | None) -> int:
    return value if type(value) is int else 0


def main() -> None:
    print(kind("a"), kind(1), kind(None), count(3), count(None))


if __name__ == "__main__":
    main()
