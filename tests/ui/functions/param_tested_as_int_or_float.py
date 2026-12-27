def describe(x):
    if isinstance(x, int):
        return f"whole {x}"
    return f"part {x:.2f}"


def kind(x):
    return "int" if type(x) is int else "float"


def half(x):
    return x / 2


def main() -> None:
    print(describe(3), describe(2.5), describe(4.0))
    print(kind(3), kind(2.5))
    print(half(3), half(2.5))


if __name__ == "__main__":
    main()
