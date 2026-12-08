def broken() -> int:
    return "a"


def caller() -> int:
    return broken() + 1


def main() -> None:
    print(caller())


if __name__ == "__main__":
    main()
