F = not True


def flip(a: bool = not False) -> bool:
    return not a


def main() -> None:
    print(F, flip(), flip(False))


if __name__ == "__main__":
    main()
