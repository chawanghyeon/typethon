def level() -> int:
    from levels import default

    return default()


def share() -> float:
    from shares import half

    return half()


def width() -> int:
    from tables import width as found

    return found()


def main() -> None:
    print(level(), share(), width())


if __name__ == "__main__":
    main()
