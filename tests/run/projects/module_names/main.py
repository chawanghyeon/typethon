from tools.greeting import hello


def where() -> str:
    return __name__


def main() -> None:
    print(where())
    print(hello("Ann"))


if __name__ == "__main__":
    main()
