def same(a: int, b: int) -> bool:
    return type(a) == type(b)


def shown(a: int) -> str:
    return str(type(a))


def second(a: int) -> str:
    return type(a, a).__name__


def nothing() -> None:
    pass


def of_none() -> str:
    return type(nothing()).__name__


def main() -> None:
    print(same(1, 2), shown(1), second(1), of_none())


if __name__ == "__main__":
    main()
