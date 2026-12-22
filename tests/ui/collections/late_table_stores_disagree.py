items = {}


def first() -> None:
    items["a"] = 1


def second() -> None:
    items["b"] = "two"


def main() -> None:
    first()
    second()


if __name__ == "__main__":
    main()
